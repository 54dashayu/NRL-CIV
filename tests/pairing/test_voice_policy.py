import pathlib, subprocess, tempfile, unittest
ROOT=pathlib.Path(__file__).resolve().parents[2]
class VoicePolicyTests(unittest.TestCase):
 def test_room_voice_admission_and_talker_ownership(self):
  code=r'''
#include "ncv_voice.h"
#include <cassert>
int main(){
 using namespace ncv;
 assert(roomVoiceAllowed(1,true,false,false,1));
 assert(roomVoiceAllowed(8,true,false,false,3));
 assert(!roomVoiceAllowed(12,true,false,false,3));
 assert(!roomVoiceAllowed(11,true,false,false,3));
 assert(!roomVoiceAllowed(1,false,false,false,3));
 assert(!roomVoiceAllowed(1,true,true,false,3));
 assert(!roomVoiceAllowed(1,true,false,true,3));
 assert(!roomCaptureAllowed(true,false,3));
 assert(!roomCaptureAllowed(false,false,3));
 assert(roomCaptureAllowed(false,true,2));
 for(unsigned char mode=0;mode<4;++mode){
  assert(roomVoiceAllowed(1,true,false,false,mode)==bool(mode&1));
  assert(roomCaptureAllowed(false,true,mode)==bool(mode&2));
 }
 VoiceOwner s;unsigned char a[7]={1},b[7]={2};
 assert(s.accept(a,true,100));assert(!s.accept(b,false,110));
 assert(s.accept(a,true,120));assert(!s.accept(b,false,400));
 assert(s.accept(b,false,700));assert(!s.authenticated);
 s.clear();assert(s.accept(a,true,701));assert(s.authenticated);
}
'''
  with tempfile.TemporaryDirectory() as d:
   src=pathlib.Path(d)/'voice.cpp';src.write_text(code);out=pathlib.Path(d)/'voice'
   subprocess.run(['c++','-std=c++17','-I'+str(ROOT/'firmware/esp32/src/lib'),str(src),'-o',str(out)],check=True)
   subprocess.run([str(out)],check=True)
