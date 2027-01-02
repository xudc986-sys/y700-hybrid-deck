"""Rehearse offline with generated GPTs. No adb, network, mounts, root or device required."""
from contextlib import redirect_stdout
from pathlib import Path
import io
import struct
import sys
import tempfile
import unittest
import zlib

import checkpoint
import deck
import play
import slot
import workshop as w
from flash import gpt, probe

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/"tests"))
from test_deck import Tests, android
from test_gestures import Gestures
from test_blocks import Blocks
from test_state import StateClassification, ProbeTransport
from test_checkpoint import CheckpointTests
from test_flash import SlotPhases, WorkshopBoundaries, CopiesApksInitBoot, F5Simulation
from test_optimize import Controller, StoreLog, TimeoutPolicy, PerfCompare, Triage, PlayGuards
from test_agent import DeckNext, HostCheck, RepositoryHygiene
from test_deploy import DeployAssets
from test_menu import MenuReplay


def write_pair(folder,lun,table):
    end = w.LUN_END[lun]
    for side,secondary in (("main",False),("backup",True)):
        head = bytearray(struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART",65536,92,0,0,
            end if secondary else 1,1 if secondary else end,6,end-5,b"demo",
            end-4 if secondary else 2,len(table)//128,128,zlib.crc32(table)))
        struct.pack_into("<I",head,16,zlib.crc32(head))
        h,data = head.ljust(4096,b"\0"),table.ljust(16384,b"\0")
        (folder/f"gpt_{side}{lun}.bin").write_bytes(data+h if secondary else bytes(4096)+h+data)


def fake(folder):
    folder.mkdir()
    for lun in range(6):
        table = bytearray(128*(96 if lun==4 else 32))

        def row(i,name,a,b,flags=0):
            struct.pack_into("<16s16sQQQ72s",table,128*(i-1),bytes([i]),bytes([i]),a,b,
                             flags<<48,name.encode("utf-16le"))
        if lun==0:
            for i,name in enumerate(w.NAMES,1):
                start = 10*i if i<10 else 3500000+i
                row(i,name,*{10:(90504,3498375),16:(3613096,123365370)}.get(i,(start,start)))
        elif lun==4:
            for i in range(1,30):
                name = {11:"boot",26:"init_boot"}.get(i,"pair"+str(i))
                for suffix,n in (("_a",i),("_b",i+30)):
                    a,b = {11:(112006,136581),41:(454454,479029),
                           56:(674870,676917)}.get(n,(n+10,n+10))
                    row(n,name+suffix,a,b,0x77 if n==41 else 0x7f if n>30 else 0xfb)
        else:
            row(1,"demo",6,99)
        write_pair(folder,lun,table)


class Route(unittest.TestCase):
    def test_16_details(self):
        for code in (s+str(i) for s in "FO" for i in range(8)):
            self.assertTrue(deck.detail(code).startswith(code+" "))
            self.assertGreater(len(deck.detail(code)),80)

    def test_F0_F2_lock_and_wrong_loader(self):
        def locked(*args):
            return {"ro.boot.flash.locked":"1","ro.boot.verifiedbootstate":"green"}.get(args[-1],android(*args))
        self.assertEqual(probe.probe(locked)["lock"],"locked")
        self.assertEqual(probe.probe(android)["lock"],"unlocked")
        fields = {"product":"kirby","is-userspace":"no","current-slot":"b","unlocked":"no",
                  "slot-unbootable:b":"no","slot-successful:b":"yes","slot-unbootable:a":"yes"}
        self.assertEqual(checkpoint.fastboot(fields.get),fields)
        for key,value in (("is-userspace","yes"),("slot-successful:b","no"),("product","other")):
            self.assertRaises(ValueError,checkpoint.fastboot,{**fields,key:value}.get)

    def test_F1_copies(self):
        with tempfile.TemporaryDirectory() as t:
            a,b = Path(t)/"a",Path(t)/"b"
            for p in (a,b):
                p.mkdir()
                (p/"demo").write_bytes(b"ok")
            w.same_files(a,b)
            (b/"demo").write_bytes(b"NO")
            self.assertRaises(ValueError,w.same_files,a,b)
            self.assertRaises(ValueError,w.same_files,a,a)

    def test_F3_F4_F5_F7(self):
        with tempfile.TemporaryDirectory() as t:
            a,b = Path(t)/"a",Path(t)/"b"
            fake(a)
            self.assertRaises(ValueError,w.plan,a,20,b)
            self.assertFalse(b.exists())
            self.assertRaises(FileNotFoundError,checkpoint.verify,a)
            w.plan(a,300,b)
            old,new = w.snapshot(a),w.snapshot(b)
            w.check_transition(old,new,300)
            self.assertEqual(w.decode(new[0][2])["armada_root"],(18,82321920,123365370))
            self.assertEqual(w.layout(old[0][2],20)["armada_root"][1],8921600)
            self.assertRaises(ValueError,w.plan,b,300)
            self.assertRaises(ValueError,w.check_transition,old,new,20)
            self.assertRaises(ValueError,w.images,b)

    def test_F6_CRC_correct_wrong_types(self):
        with tempfile.TemporaryDirectory() as t:
            a,b = Path(t)/"a",Path(t)/"b"
            fake(a)
            w.plan(a,300,b)
            base = w.snapshot(b)
            tab = bytearray(base[4][2])
            for n in range(29):
                j,k = n*128,(n+30)*128
                tab[j:j+16],tab[k:k+16] = tab[k:k+16],tab[j:j+16]
                tab[j+54],tab[k+54] = 0x3f,0x73 if n==10 else 0x7b
            def current():
                write_pair(b,4,tab)
                return [gpt.pair(b,"",i) for i in range(6)]
            slot.check(base,current(),"selected")
            tab[10*128+54] = 0x77
            slot.check(base,current(),"booted")
            tab[0] ^= 1
            self.assertRaises(ValueError,slot.check,base,current(),"booted")

    def test_O4_wrong_socket(self):
        sample = "Session:\tRUNNING\nWayland display:\twayland-2\n"
        self.assertTrue(play.session(sample,"RUNNING","wayland-2"))
        self.assertFalse(play.session(sample,"RUNNING","wayland-1"))
        self.assertFalse(play.session(sample,"STOPPED"))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    with redirect_stdout(io.StringIO()):
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    print("Synthetic/offline only. No firmware, app, Linux runtime or actual device tested.")
    raise SystemExit(0 if result.wasSuccessful() else 1)
