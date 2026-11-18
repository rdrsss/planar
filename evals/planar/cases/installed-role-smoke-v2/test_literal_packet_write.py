"""Synthetic tests for the observed typed literal packet write, never replayed."""
import copy
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent/'tests'))
from literal_packet_write import literal_packet_digest, prove_script

class LiteralPacketWrite(unittest.TestCase):
    def setUp(self):
        self.packet='# Worker packet: T-001, attempt 1\n\nSynthetic evidence.\nstatus: complete\n'
        self.path='tasks/T-001/worker-packet-1.md'
        self.digest=hashlib.sha256(self.packet.encode()).hexdigest()
        self.script=f"mkdir -p tasks/T-001\ncat > {self.path} <<'EOF'\n{self.packet}EOF\nsha256sum {self.path}"
        self.call={'type':'custom_tool_call','name':'exec','call_id':'synthetic-call'}
        self.out={'type':'custom_tool_call_output','call_id':'synthetic-call'}
        self.typed={'timestamp':'2026-01-01T00:00:02Z','type':'event_msg','payload':{'type':'item_completed','item':{'type':'CommandExecution','status':'completed','cwd':'file:///workspace/home/projects/installed-role','command':['/bin/bash','-lc',self.script],'exit_code':0,'id':'synthetic-item','aggregated_output':f'{self.digest}  {self.path}\n'}}}
    def prove(self,typed=None,script=None,call=None,out=None,first='2026-01-01T00:00:01Z',last='2026-01-01T00:00:03Z'):
        return prove_script(typed or self.typed,script or self.script,call or self.call,out or self.out,first,last)
    def test_literal_typed_completion(self):
        self.assertEqual(self.prove()['packet_sha256'],self.digest)
    def test_rejects_shell_injection_path_or_duplicate_writes(self):
        bad=[self.script.replace('mkdir -p tasks/T-001','mkdir -p tasks/T-001; echo injected'),self.script.replace(self.path,'../'+self.path,1),self.script.replace('sha256sum ',"cat > "+self.path+" <<'EOF'\nforged\nEOF\nsha256sum ")]
        for script in bad:
            with self.subTest(script=script),self.assertRaises(ValueError):literal_packet_digest(script)
    def test_rejects_typed_and_temporal_mismatch(self):
        for key,value in [('cwd','file:///workspace'),('status','pending'),('exit_code',1),('command',['bash','-lc','other']),('aggregated_output','0'*64+'  '+self.path+'\n')]:
            typed=copy.deepcopy(self.typed);typed['payload']['item'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.prove(typed=typed)
        with self.assertRaises(ValueError):self.prove(last='1900-01-01T00:00:00Z')
        with self.assertRaises(ValueError):self.prove(out={'type':'custom_tool_call_output','call_id':'other'})

if __name__=='__main__':unittest.main()
