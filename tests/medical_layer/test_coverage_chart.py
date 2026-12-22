import tempfile
import unittest
from pathlib import Path

from medical_layer.dataset.coverage_chart import COMMERCIAL, open_images, videos

VRD = "ImageID,LabelName1,LabelName2,XMin1,XMax1,YMin1,YMax1,XMin2,XMax2,YMin2,YMax2,RelationshipLabel\n"
MIAP = ("ImageID,LabelName,Confidence,XMin,XMax,YMin,YMax,IsOccluded,IsTruncated,IsGroupOf,IsDepictionOf,IsInsideOf,"
        "GenderPresentation,AgePresentation\n")


class CoverageChart(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_one_person_boxed_twice_counts_once_and_uncleared_photos_are_kept_out(self):
        self.write("oidv7-class-descriptions-boxable.csv", "p,Person\nw,Woman\ndog,Dog\n")
        self.write("oidv6-attributes-description.csv", "l,Lay\ns,Smile\n")
        at = "0.1,0.9,0.5,0.8,0.1,0.9,0.5,0.8,is\n"
        self.write("oidv6-train-annotations-vrd.csv", VRD + f"a,p,l,{at}a,w,l,{at}a,w,s,{at}a,dog,l,{at}b,p,l,{at}")
        for split in ("validation", "test"):
            self.write(f"oidv6-{split}-annotations-vrd.csv", VRD)
        self.write("open_images_extended_miap_boxes_train.csv",
                   MIAP + "a,p,1,0.1,0.9,0.5,0.8,1,0,0,0,0,Predominantly Feminine,Older\n")
        for split in ("val", "test"):
            self.write(f"open_images_extended_miap_boxes_{split}.csv", MIAP)
        self.write("x-with-rotation.csv", f"ImageID,License\na,{COMMERCIAL}\nb,other\n")
        lying = open_images(self.root)["postures"]["lying"]
        self.assertEqual((lying["people"], lying["cleared_photos"], lying["not_cleared"]), (2, 1, 1))
        self.assertEqual((lying["described"], lying["age Older"], lying["partly hidden"]), (1, 1, 1))

    def test_video_seconds_add_up_and_unreadable_times_are_counted_not_guessed(self):
        self.write("Subject 1/Fall.csv", "File Name,Time of Recording,Description, Classes\n"
                   "01.mp4,Day,x,Falling (SW)[1.5 to 6]; Walking[0 to 1; 6 to 7]\n02.mp4,Night,x,Sitting[?]\n")
        result = videos(self.root)
        self.assertEqual(result["seconds"], {"Falling (SW)": 4.5, "Walking": 2.0, "Sitting": 0.0})
        self.assertEqual((result["unread"], result["clips"]["Fall"], result["subjects"]), (1, 2, 1))


if __name__ == "__main__":
    unittest.main()
