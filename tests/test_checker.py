from __future__ import annotations

import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".vendor"))
sys.path.insert(0, str(ROOT / "src"))

import can
from can.io.blf import BLFWriter

from can_checker_core import analyze_with_dbc_map, auto_map_channels, export_reports, load_dbc_map


DBC_A = """VERSION ""

NS_ :
    NS_DESC_
    CM_
    BA_DEF_
    BA_
    VAL_
    CAT_DEF_
    CAT_
    FILTER
    BA_DEF_DEF_
    EV_DATA_
    ENVVAR_DATA_
    SGTYPE_
    SGTYPE_VAL_
    BA_DEF_SGTYPE_
    BA_SGTYPE_
    SIG_TYPE_REF_
    VAL_TABLE_
    SIG_GROUP_
    SIG_VALTYPE_
    SIGTYPE_VALTYPE_
    BO_TX_BU_
    BA_DEF_REL_
    BA_REL_
    BA_DEF_DEF_REL_
    BU_SG_REL_
    BU_EV_REL_
    BU_BO_REL_
    SG_MUL_VAL_

BS_:

BU_: ECU

BA_DEF_ BO_  "GenMsgCycleTime" INT 0 65535;

BO_ 256 SpeedMsg: 8 ECU
 SG_ Speed : 0|16@1+ (1,0) [0|100] "km/h" ECU
 SG_ AliveCounter : 16|4@1+ (1,0) [0|15] "" ECU
BA_ "GenMsgCycleTime" BO_ 256 100;
"""


DBC_B = """VERSION ""

NS_ :
    NS_DESC_
    CM_
    BA_DEF_
    BA_
    VAL_
    CAT_DEF_
    CAT_
    FILTER
    BA_DEF_DEF_
    EV_DATA_
    ENVVAR_DATA_
    SGTYPE_
    SGTYPE_VAL_
    BA_DEF_SGTYPE_
    BA_SGTYPE_
    SIG_TYPE_REF_
    VAL_TABLE_
    SIG_GROUP_
    SIG_VALTYPE_
    SIGTYPE_VALTYPE_
    BO_TX_BU_
    BA_DEF_REL_
    BA_REL_
    BA_DEF_DEF_REL_
    BU_SG_REL_
    BU_EV_REL_
    BU_BO_REL_
    SG_MUL_VAL_

BS_:

BU_: ECU

BO_ 512 BodyMsg: 8 ECU
 SG_ Lamp : 0|8@1+ (1,0) [0|1] "" ECU
"""


class CheckerTests(unittest.TestCase):
    def test_analysis_auto_maps_channels_and_reports_failures(self) -> None:
        tmp_path = ROOT / "tests" / "_tmp_case"
        if tmp_path.exists():
            shutil.rmtree(tmp_path)
        tmp_path.mkdir(parents=True, exist_ok=True)
        try:
            infor_dbc = tmp_path / "infor.dbc"
            body_dbc = tmp_path / "body.dbc"
            blf_path = tmp_path / "sample.blf"
            infor_dbc.write_text(DBC_A, encoding="ascii")
            body_dbc.write_text(DBC_B, encoding="ascii")

            with BLFWriter(str(blf_path)) as writer:
                writer.on_message_received(
                    can.Message(
                        timestamp=1.000,
                        arbitration_id=0x100,
                        data=bytes([50, 0, 0x00, 0, 0, 0, 0, 0]),
                        is_extended_id=False,
                        channel=0,
                    )
                )
                writer.on_message_received(
                    can.Message(
                        timestamp=1.100,
                        arbitration_id=0x100,
                        data=bytes([55, 0, 0x01, 0, 0, 0, 0, 0]),
                        is_extended_id=False,
                        channel=0,
                    )
                )
                writer.on_message_received(
                    can.Message(
                        timestamp=1.260,
                        arbitration_id=0x100,
                        data=bytes([150, 0, 0x03, 0, 0, 0, 0, 0]),
                        is_extended_id=False,
                        channel=0,
                    )
                )
                writer.on_message_received(
                    can.Message(
                        timestamp=2.000,
                        arbitration_id=0x200,
                        data=bytes([1, 0, 0, 0, 0, 0, 0, 0]),
                        is_extended_id=False,
                        channel=1,
                    )
                )

            databases = load_dbc_map({"Infor": infor_dbc, "Body": body_dbc})
            mappings = auto_map_channels(blf_path, databases)
            self.assertEqual([(item.raw_channel, item.bus_name) for item in mappings], [(0, "Infor"), (1, "Body")])

            result = analyze_with_dbc_map(blf_path, databases, channel_mappings=mappings)
            self.assertEqual(result.channel_offset, 1)

            self.assertEqual(result.summary.total_frames, 4)
            self.assertEqual(result.summary.mapped_frames, 4)
            self.assertEqual(result.summary.decoded_frames, 4)
            self.assertEqual(result.summary.range_failures, 1)
            self.assertEqual(result.summary.cycle_failures, 1)
            self.assertEqual(result.summary.alive_failures, 1)

            status_by_message = {
                (row.bus_name, row.message_name): row.status for row in result.message_rows
            }
            self.assertEqual(status_by_message[("Infor", "SpeedMsg")], "FAIL")
            self.assertEqual(status_by_message[("Body", "BodyMsg")], "PASS")

            export_dir = tmp_path / "export"
            created = export_reports(result, export_dir)
            self.assertTrue((export_dir / "message_pass.csv").exists())
            self.assertTrue((export_dir / "message_fail.csv").exists())
            self.assertTrue((export_dir / "signal_pass.csv").exists())
            self.assertTrue((export_dir / "signal_fail.csv").exists())
            self.assertTrue((export_dir / "report.html").exists())
            self.assertTrue((export_dir / "by_bus" / "infor_messages.csv").exists())
            self.assertTrue((export_dir / "by_bus" / "body_messages.csv").exists())
            self.assertGreaterEqual(len(created), 10)

            quick_export_dir = tmp_path / "quick_export"
            quick_created = export_reports(result, quick_export_dir, include_html=False)
            self.assertTrue((quick_export_dir / "message_report.csv").exists())
            self.assertFalse((quick_export_dir / "report.html").exists())
            self.assertTrue(all(path.name != "report.html" for path in quick_created))
        finally:
            if tmp_path.exists():
                shutil.rmtree(tmp_path)


if __name__ == "__main__":
    unittest.main()
