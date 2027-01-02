"""Exercise only the simulator. Never send a power command to the real port."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
import unittest
import tempfile
import y700_sleep as app

host = '127.0.0.1'
port = app.PORT+1


def wait(r, expected, seconds=4):
    start=time.monotonic()
    while time.monotonic()-start<seconds:
        if r.tick()==expected:
            return True
        time.sleep(.025)
    return False


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        csc = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        subprocess.run([csc, "/nologo", "/target:winexe", "/out:"+str(folder/"Y700Sleep.exe"),
                        Path(__file__).resolve().with_name("Receiver.cs")], check=True)
        cls.key = secrets.token_bytes(32)
        (folder/'test.key').write_bytes(cls.key)
        cls.proc = subprocess.Popen([folder/'Y700Sleep.exe','--simulate'],creationflags=subprocess.CREATE_NO_WINDOW)
        time.sleep(.45)
        assert cls.proc.poll() is None

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(5)


    def remote(self, key=None, dest=port):
        r=app.Remote(key or self.key,[host],dest)
        self.addCleanup(r.sock.close)
        return r

    def test_click_and_replay(self):
        r=self.remote()
        self.assertFalse(r.click())
        self.assertTrue(wait(r,'ready'))
        ident, nonce = r.grant
        self.assertTrue(r.click())
        self.assertFalse(r.click())
        self.assertTrue(wait(r,'simulated'))
        r.send(r.address,'hibernate',ident,nonce)
        r.sock.settimeout(.25)
        with self.assertRaises(socket.timeout):
            r.sock.recv(512)

    def test_lost_network_and_return(self):
        r=self.remote()
        self.assertTrue(wait(r,'ready'))
        r.next_probe=app.clock()+30
        self.assertTrue(wait(r,'offline'))
        self.assertFalse(r.click())
        r.next_probe=0
        self.assertTrue(wait(r,'ready'))

    def test_wrong_key(self):
        r=self.remote(secrets.token_bytes(32))
        self.assertFalse(wait(r,'ready',.5))
        self.assertFalse(r.click())

    def test_forged_ack(self):
        r=self.remote()
        self.assertTrue(wait(r,'ready'))
        r.send=lambda *args: True
        r.click()
        now=app.clock()
        r.receive(app.packet(b'bad','suspending',r.action),r.address,now)
        self.assertEqual(r.state,'sending')
        r.receive(app.packet(self.key,'sent',r.action),r.address,now)
        self.assertEqual(r.state,'sent')
        r.until=now-.1
        self.assertEqual(r.tick(),'requested')
        r.receive(app.packet(self.key,'suspending',r.action),r.address,now)
        self.assertEqual(r.state,'asleep')
        self.assertFalse(r.click())

    def test_expired_grant(self):
        r=self.remote()
        self.assertTrue(wait(r,'ready'))
        r.next_probe = app.clock()+20
        time.sleep(5.2)
        self.assertFalse(r.click())
        r.send(r.address,'hibernate',*r.grant)
        r.sock.settimeout(.25)
        with self.assertRaises(socket.timeout):
            r.sock.recv(512)


if __name__=='__main__':
    unittest.main()
