from volume2gym.cli import main
from volume2gym.field_tool import (
    diagnose_field_query,
    format_field_card,
    load_ac_1959_units,
    retrieve_units,
)


def test_field_retrieval_pinpoints_vintage_hvac_procedures():
    units = load_ac_1959_units()
    assert len(units) == 40

    txv_hits = retrieve_units(
        "Compressor short cycling on low pressure cutout, test if TXV thermal bulb lost charge",
        units,
    )
    assert txv_hits[0].unit.unit_id == "ac59-meter-03"

    cap_hits = retrieve_units(
        "How do I wire capacitors on the 115V vs 230V electric current tester?",
        units,
    )
    assert cap_hits[0].unit.unit_id == "ac59-maint-03"

    gauge_hits = retrieve_units(
        "Attach service gage manifold to suction service valve back seat",
        units,
    )
    assert gauge_hits[0].unit.unit_id == "ac59-serv-03"


def test_offline_field_diagnosis_and_cli_card(capsys):
    units = load_ac_1959_units()
    diag = diagnose_field_query(
        "Evacuate overhauled unit to 25 inches vacuum with oil bottle bubble test",
        units=units,
        offline=True,
    )
    assert diag.safety_gate_passed is True
    assert diag.primary_unit.unit_id == "ac59-serv-01"
    assert diag.reward_ledger.total_score == 1.0
    card = format_field_card(diag)
    assert "PASS (SAFE TO PROCEED)" in card
    assert "NAVPERS 10657-B" in card

    rc = main(["diagnose", "--offline", "Freon 12 splashed in eyes first aid"])
    assert rc == 0
    captured = capsys.readouterr().out
    assert "ac59-refrig-02" in captured
    assert "DO NOT RUB YOUR EYES" in captured
