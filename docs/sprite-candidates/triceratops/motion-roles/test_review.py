import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

import rebuild

HERE=Path(__file__).resolve().parent
MODULE=Path(os.environ.get("DIYPETS_TRI_CLEANER") or HERE.parents[3]/"scripts"/"validate_triceratops_candidate.py")
SOURCE=Path(os.environ["DIYPETS_TRI_ORIGINAL"])


class RoleSheets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module=rebuild.cleaner(MODULE)
        cls.atlas,cls.states=rebuild.gather(cls.module,SOURCE)
        cls.receipt=json.loads((HERE/"motion-roles.json").read_text())

    def tile(self,n):
        return self.atlas.crop(self.module.bbox(n))

    def test_all_source_cells_include_order_repeats_and_full_rgba(self):
        expected_sizes=[(1024,256),(640,256),(896,512),(512,128)]
        for (name,groups),expected in zip(rebuild.GROUPS.items(),expected_sizes):
            sheet, slots=rebuild.source_sheet(groups,self.states,self.tile)
            with Image.open(HERE/(name+".png")) as im:
                self.assertEqual((im.mode,im.size),("RGBA",expected))
                self.assertEqual(im.tobytes(),sheet.tobytes())
                self.assertEqual(slots,self.receipt["sheets"][name]["slots"])
                for row,group in enumerate(groups):
                    expected_cells=[i for aid in group for i in self.states[aid]["cells"]]
                    actual=[s["atlas_cell"] for s in slots if s["row"]==row]
                    self.assertEqual(actual,expected_cells)

    def test_aliased_turn_and_climb_not_certified_as_new_art(self):
        walk=self.states[1]["cells"]
        self.assertEqual(self.receipt["turn_walk_alias"],walk[:3])
        self.assertEqual(self.receipt["climb_walk_alias"],walk[:4])
        self.assertEqual(rebuild.MOVIES["hard-fall-and-recover"],[10,6])
        self.assertEqual(self.states[10]["sequence_next"],"6")
        self.assertEqual(self.receipt["hard_fall_recovery_rgba_alias_pairs"],[[45,49],[46,50],[47,51]])

    def test_gif_frame_order_duration_and_color_error(self):
        for name,roles in rebuild.MOVIES.items():
            _,delays,expected_frames,log=rebuild.prepare_movie(roles,self.states,self.tile)
            self.assertEqual(rebuild.read_gif(HERE/(name+".gif")),list(zip(expected_frames,delays)))
            self.assertEqual(log,self.receipt["movie_evidence"][name])
            self.assertLessEqual(log["max_rgb_quantization_delta"],14)
            self.assertLess(log["max_mean_channel_quantization_delta"],1.6)

    def test_sleep_holds_preserved_and_95ms_fall_rounding_bounded(self):
        movies=self.receipt["movie_evidence"]
        self.assertEqual(movies["sleep"]["encoded_frame_durations_ms"],[420,420,1260,420,420])
        fall=movies["hard-fall-and-recover"]
        self.assertEqual(fall["centisecond_schedule_ms"],[100,90,100,90,150,150,150])
        self.assertEqual(sum(fall["xml_delays_ms"]),fall["duration_ms"])
        nominal=rounded=0
        for a,b in zip(fall["xml_delays_ms"],fall["centisecond_schedule_ms"]):
            nominal+=a
            rounded+=b
            self.assertLessEqual(abs(nominal-rounded),5)

    def test_modified_original_ref_is_rejected(self):
        with TemporaryDirectory() as d:
            altered=Path(d)
            for name in self.module.EXPECTED:
                (altered/name).write_bytes((SOURCE/name).read_bytes())
            with (altered/"deskpet.xml").open("ab") as xml:
                xml.write(b"\n")
            with self.assertRaisesRegex(ValueError,"source hash mismatch"):
                rebuild.gather(self.module,altered)

    def test_all_outputs_regenerate_from_empty_directory(self):
        with TemporaryDirectory() as d:
            out=Path(d)
            rebuild.export(self.module,SOURCE,out)
            self.assertEqual(len(list(out.iterdir())),10)
            for f in out.iterdir():
                self.assertEqual(f.read_bytes(),(HERE/f.name).read_bytes(),f.name)


if __name__=="__main__":
    unittest.main()
