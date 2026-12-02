import pathlib, subprocess, tempfile, unittest
ROOT=pathlib.Path(__file__).resolve().parents[2]
class RoomStateTests(unittest.TestCase):
 def test_room_state_machine(self):
  code=r'''
#include "ncv_room.h"
#include <cassert>
int main(){
 ncv::RoomState s; unsigned char out[5];
 s.configure(false,1);s.heartbeat(100);assert(!s.request(101,out));
 s.configure(true,1002);assert(!s.request(101,out));
 s.heartbeat(102);assert(s.request(103,out));assert(out[0]==1&&out[3]==3&&out[4]==234);
 unsigned char bad[]={1,0,0,3,234,'e','r','r','o','r'};s.reply(bad,sizeof(bad));assert(!s.joined);
 assert(!s.request(104,out));assert(s.request(3104,out));
 unsigned char wrong[]={1,0,0,0,1,'o','k'};s.reply(wrong,sizeof(wrong));assert(!s.joined);
 unsigned char good[]={1,0,0,3,234,'1','0','0','2'};s.reply(good,sizeof(good));assert(s.joined);
 assert(!s.request(3105,out));assert(!s.request(12000,out));assert(!s.joined);
 s.heartbeat(12001);assert(s.request(12002,out));
 s.configure(false,1002);s.heartbeat(13000);assert(!s.request(13001,out));
 s.configure(true,0);s.heartbeat(14000);assert(s.request(14001,out));assert(out[4]==0);
}
'''
  with tempfile.TemporaryDirectory() as d:
   src=pathlib.Path(d)/'room.cpp';src.write_text(code);out=pathlib.Path(d)/'room'
   subprocess.run(['c++','-std=c++17','-I'+str(ROOT/'firmware/esp32/src/lib'),str(src),'-o',str(out)],check=True)
   subprocess.run([str(out)],check=True)
