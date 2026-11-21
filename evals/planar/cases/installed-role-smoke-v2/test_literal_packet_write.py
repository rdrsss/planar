"""Synthetic tests for the observed typed literal packet write, never replayed."""
import copy
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent/'tests'))
from literal_packet_write import check_output, literal_packet_digest, prove_receipt, prove_script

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
    def test_receipt_alone_proves_the_literal_write(self):
        proof=prove_receipt(self.typed,self.digest)
        self.assertEqual(proof['packet_sha256'],self.digest)
        self.assertEqual(proof['native_item_id'],'synthetic-item')
        self.assertNotIn('wrapper_call_id',proof)
    def test_receipt_rejects_typed_and_digest_mismatch(self):
        for key,value in [('cwd','file:///workspace'),('status','pending'),('exit_code',1),('exit_code','0'),('command',['bash','-lc',self.script]),
                          ('command',['/bin/bash','-lc','other']),('aggregated_output','0'*64+'  '+self.path+'\n'),('aggregated_output','')]:
            typed=copy.deepcopy(self.typed);typed['payload']['item'][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):prove_receipt(typed,self.digest)
        with self.assertRaises(ValueError):prove_receipt(self.typed,'0'*64)
        typed=copy.deepcopy(self.typed);typed['payload']['type']='other'
        with self.assertRaises(ValueError):prove_receipt(typed,self.digest)

PROJECT='/workspace/home/projects/installed-role'


class AcceptedSpellings(unittest.TestCase):
    """Layout is canonicalised first; what is proven afterwards is exactly what was proven before."""
    def setUp(self):
        self.packet='# Worker packet: T-001, attempt 1\n\nSynthetic evidence.\nstatus: complete\n'
        self.path='tasks/T-001/worker-packet-1.md'
        self.digest=hashlib.sha256(self.packet.encode()).hexdigest()
    def script(self,head=None,marker="'EOF'",end='EOF',tail=None,packet=None):
        head=head if head is not None else f"mkdir -p tasks/T-001\ncat > {self.path} <<{marker}\n"
        tail=tail if tail is not None else f"sha256sum {self.path}"
        return f"{head}{self.packet if packet is None else packet}{end}\n{tail}"
    def digest_of(self,script): return literal_packet_digest(script)[0]
    def test_joined_and_cd_forms(self):
        for head in (f"mkdir -p tasks/T-001 && cat > {self.path} <<'EOF'\n", f"cd {PROJECT} && mkdir -p tasks/T-001 && cat > {self.path} <<'EOF'\n",
                     f"cd {PROJECT} && mkdir -p tasks/T-001\ncat > {self.path} <<'EOF'\n", f"cd {PROJECT}\nmkdir -p tasks/T-001\ncat > {self.path} <<'EOF'\n"):
            with self.subTest(head=head): self.assertEqual(self.digest_of(self.script(head=head)),self.digest)
    def test_marker_quoting_and_spacing(self):
        for head in (f"mkdir -p tasks/T-001\ncat >{self.path} <<'EOF'\n", f"mkdir -p tasks/T-001\ncat > {self.path} << 'EOF'\n",
                     f'mkdir -p tasks/T-001\ncat > {self.path} <<"EOF"\n', f"mkdir -p tasks/T-001\ncat > {self.path} <<\\EOF\n"):
            with self.subTest(head=head): self.assertEqual(self.digest_of(self.script(head=head)),self.digest)
    def test_unquoted_marker_only_with_a_clean_body(self):
        head=f"mkdir -p tasks/T-001\ncat > {self.path} <<EOF\n"
        self.assertEqual(self.digest_of(self.script(head=head)),self.digest)
        for body in ('cost $HOME\n','run `date`\n','a\\nb\n','$(id)\n'):
            with self.subTest(body=body),self.assertRaises(ValueError): literal_packet_digest(self.script(head=head,packet=self.packet+body))
        # The same bodies are fine behind a quoted marker, which does not expand them.
        self.assertEqual(self.digest_of(self.script(packet=self.packet+'cost $HOME\n')),hashlib.sha256((self.packet+'cost $HOME\n').encode()).hexdigest())
    def test_hash_inputs_in_any_order_and_spelling(self):
        absolute=f'{PROJECT}/{self.path}'
        for tail,inputs in ((f'sha256sum /workspace/home/settings.yaml {self.path}',['/workspace/home/settings.yaml',self.path]),
                            (f'sha256sum {absolute}',[absolute]),(f'sha256sum "{self.path}" tasks.md',[self.path,'tasks.md'])):
            with self.subTest(tail=tail): self.assertEqual(literal_packet_digest(self.script(tail=tail))[1],inputs)
        script=self.script(tail=f'sha256sum /workspace/home/settings.yaml {self.path}')
        out='1'*64+'  /workspace/home/settings.yaml\n'+self.digest+f'  {self.path}\n'
        self.assertEqual(check_output(out,self.digest,literal_packet_digest(script)[1]),2)
        self.assertEqual(check_output(f'{self.digest} *{self.path}\n',self.digest,[self.path]),1)
    def test_output_must_match_declared_order_count_and_packet_hash(self):
        inputs=['/workspace/home/settings.yaml',self.path]
        for label,out in (('wrong packet hash','1'*64+'  /workspace/home/settings.yaml\n'+'2'*64+f'  {self.path}\n'),
                          ('swapped order',self.digest+f'  {self.path}\n'+'1'*64+'  /workspace/home/settings.yaml\n'),
                          ('missing line','1'*64+'  /workspace/home/settings.yaml\n'),('no hash line',''),
                          ('oversize','1'*64+'  /workspace/home/settings.yaml\n'*500)):
            with self.subTest(output=label),self.assertRaises(ValueError): check_output(out,self.digest,inputs)
    def test_other_joiners_commands_and_writes_stay_refused(self):
        bad={'semicolon after mkdir':f"mkdir -p tasks/T-001; echo x\ncat > {self.path} <<'EOF'\n",
             'or joiner':f"mkdir -p tasks/T-001 || cat > {self.path} <<'EOF'\n",
             'extra command':f"mkdir -p tasks/T-001 && rm -rf x && cat > {self.path} <<'EOF'\n",
             'cd elsewhere':f"cd /tmp && mkdir -p tasks/T-001 && cat > {self.path} <<'EOF'\n",
             'append to packet':f"mkdir -p tasks/T-001\ncat >> {self.path} <<'EOF'\n",
             'path traversal':f"mkdir -p tasks/T-001\ncat > ../{self.path} <<'EOF'\n",
             'redirect after marker':f"mkdir -p tasks/T-001\ncat > {self.path} <<'EOF' > /tmp/x\n",
             'pipe':f"mkdir -p tasks/T-001 && cat > {self.path} <<'EOF' | tee x\n"}
        for label,head in bad.items():
            with self.subTest(head=label),self.assertRaises(ValueError): literal_packet_digest(self.script(head=head))
        for label,tail in {'second command':f'sha256sum {self.path}; rm x','pipe':f'sha256sum {self.path} | cat','redirect':f'sha256sum {self.path} > out',
                           'substitution':'sha256sum $(echo x)','no packet':'sha256sum tasks.md','other file':f'sha256sum {self.path} /etc/passwd',
                           'duplicate':f'sha256sum {self.path} {self.path}'}.items():
            with self.subTest(tail=label),self.assertRaises(ValueError): literal_packet_digest(self.script(tail=tail))
        second=self.script().replace('sha256sum',f"cat > {self.path} <<'EOF'\nforged\nEOF\nsha256sum",1)
        with self.assertRaises(ValueError): literal_packet_digest(second)
    def test_declarative_session_files_keep_their_allowlist(self):
        extra="cat > tasks/T-001/session-W1-1.md <<'EOF'\nobservation\nEOF\n"
        script=self.script(head=f"mkdir -p tasks/T-001\n{extra}cat > {self.path} <<'EOF'\n")
        self.assertEqual(self.digest_of(script),self.digest)
        other="cat > tasks/T-001/notes.md <<'EOF'\nx\nEOF\n"
        with self.assertRaises(ValueError): literal_packet_digest(self.script(head=f"mkdir -p tasks/T-001\n{other}cat > {self.path} <<'EOF'\n"))


if __name__=='__main__':unittest.main()
