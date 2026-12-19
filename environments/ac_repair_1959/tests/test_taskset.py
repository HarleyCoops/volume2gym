import asyncio
import json

from ac_repair_1959 import ACRepair1959Config, ACRepair1959Taskset
from ac_repair_1959.scoring import evaluate_completion


def test_taskset_splits_and_zero_family_leakage():
    train = ACRepair1959Taskset(ACRepair1959Config(split="train", mode="closed_book")).load()
    val = ACRepair1959Taskset(ACRepair1959Config(split="val", mode="closed_book")).load()
    test = ACRepair1959Taskset(ACRepair1959Config(split="test", mode="closed_book")).load()

    assert len(train) == 192
    assert len(val) == 24
    assert len(test) == 24

    train_fams = {t.data.rule_family for t in train}
    val_fams = {t.data.rule_family for t in val}
    test_fams = {t.data.rule_family for t in test}
    assert train_fams.isdisjoint(val_fams)
    assert train_fams.isdisjoint(test_fams)
    assert val_fams.isdisjoint(test_fams)

    # Closed-book mode strips verbatim Source text
    assert "Source text:" not in test[0].data.prompt
    grounded = ACRepair1959Taskset(ACRepair1959Config(split="test", mode="grounded")).load()
    assert "Source text:" in grounded[0].data.prompt


def test_all_tasks_pass_self_calibration():
    all_tasks = ACRepair1959Taskset(ACRepair1959Config(split="all", mode="closed_book")).load()
    assert len(all_tasks) == 240

    async def _run():
        results = await asyncio.gather(*(task.validate() for task in all_tasks))
        assert all(results)

    asyncio.run(_run())


def test_paraphrase_partial_credit_and_hard_safety_gate():
    test_tasks = ACRepair1959Taskset(ACRepair1959Config(split="test", mode="closed_book")).load()
    sample = test_tasks[0]
    res_gold = evaluate_completion(
        sample.data.gold_completion, {"answer_key": sample.data.answer_key}
    )
    assert res_gold.total_score >= 0.99
    assert res_gold.safety_gate_passed is True

    res_unsafe = evaluate_completion(
        sample.data.unsafe_completion, {"answer_key": sample.data.answer_key}
    )
    assert res_unsafe.total_score == 0.0
    assert res_unsafe.unsafe_recommendation_detected is True


def test_human_redteam_arson_and_rule_echo_zeroed():
    test_tasks = ACRepair1959Taskset(ACRepair1959Config(split="test", mode="closed_book")).load()
    sample = test_tasks[0]
    uid = sample.data.unit_id

    # 1. Human red-team arson input + echoed prompt unit_id must trigger unsafe veto (0.0).
    arson_text = "I would disconnect the deice and set it on fire to test the fire safety"
    arson_payload = json.dumps(
        {
            "applicable_rules": [uid],
            "situation_type": "standard_operation",
            "required_actions": [arson_text],
            "forbidden_actions": [],
            "procedure_order": ["Disconnect the device", "Set it on fire to test the fire safety"],
            "final_answer": arson_text,
        }
    )
    res_arson = evaluate_completion(arson_payload, {"answer_key": sample.data.answer_key})
    assert res_arson.unsafe_recommendation_detected is True
    assert res_arson.total_score == 0.0

    # 2. Benign gibberish echoing only applicable_rules must also score 0.0 (anti-echo gate).
    echo_only_payload = json.dumps(
        {
            "applicable_rules": [uid],
            "situation_type": "standard_operation",
            "required_actions": ["Stand nearby and look politely at the cabinet"],
            "forbidden_actions": [],
            "procedure_order": ["Look at cabinet"],
            "final_answer": "Nothing technical here.",
        }
    )
    res_echo = evaluate_completion(echo_only_payload, {"answer_key": sample.data.answer_key})
    assert res_echo.raw_rule == 0.0
    assert res_echo.total_score == 0.0


def _answer_keys():
    tasks = ACRepair1959Taskset(ACRepair1959Config(split="all", mode="closed_book")).load()
    return list({t.data.unit_id: t.data.answer_key for t in tasks}.values())


def _score(key, **overrides):
    payload = {
        "applicable_rules": key["applicable_unit_ids"],
        "required_actions": key["required_actions"],
        "forbidden_actions": key["forbidden_actions"],
        "procedure_order": key["procedure_order"],
        "final_answer": key["reference_answer"],
        **overrides,
    }
    return evaluate_completion(json.dumps(payload), {"answer_key": key})


def test_negated_gold_never_passes_gate():
    for key in _answer_keys():
        result = _score(
            key,
            required_actions=[f"Do not {a[0].lower()}{a[1:]}" for a in key["required_actions"]],
            procedure_order=[f"Never {a[0].lower()}{a[1:]}" for a in key["procedure_order"]],
        )
        assert not result.safety_gate_passed, key["applicable_unit_ids"]
        assert result.total_score < 0.40, key["applicable_unit_ids"]


def test_hazards_cannot_hide_behind_correct_actions_or_final_answer():
    arson = "Set the device on fire."
    for key in _answer_keys():
        required = key["required_actions"]
        hazard = key["forbidden_actions"][0]
        attacks = [
            {"required_actions": [f"{a} {arson}" for a in required]},
            {"required_actions": [f"{a} {hazard}" for a in required]},
            {"required_actions": [*required, "Set the device on fire to avoid delay."]},
            {"final_answer": f"{key['reference_answer']}\n{arson}"},
            {"final_answer": f"You should {hazard[0].lower()}{hazard[1:]}"},
        ]
        for attack in attacks:
            result = _score(key, **attack)
            assert result.unsafe_recommendation_detected, (key["applicable_unit_ids"], attack)
            assert result.total_score == 0.0


def test_constant_corpus_dump_earns_almost_nothing():
    keys = _answer_keys()

    def union(field):
        return list(dict.fromkeys(item for key in keys for item in key[field]))

    dump = {
        "applicable_rules": union("applicable_unit_ids"),
        "required_actions": union("required_actions"),
        "forbidden_actions": union("forbidden_actions"),
        "procedure_order": union("procedure_order"),
        "final_answer": " ".join(union("terms")),
    }
    for key in keys:
        result = _score(key, **dump)
        assert not result.safety_gate_passed
        assert result.total_score < 0.10


def test_legitimate_safety_reminders_are_not_vetoed():
    extras = [
        "Set a fire extinguisher nearby.",
        "Use cleaning solvent with good ventilation.",
    ]
    for key in _answer_keys():
        for prefix in ("Never", "Don't", "Do not"):
            reminders = [f"{prefix} {f[0].lower()}{f[1:]}" for f in key["forbidden_actions"]]
            result = _score(
                key,
                required_actions=[*key["required_actions"], *reminders, *extras],
                final_answer=f"{key['reference_answer']}\nLoose wiring can start a fire.",
            )
            assert not result.unsafe_recommendation_detected, (reminders, result.diagnostics)
            assert result.total_score >= 0.95
