import asyncio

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
