#!/usr/bin/env python3
"""Host-only regression: no sockets, serial devices or ESP hardware."""
import os, pathlib, subprocess, tempfile
root=pathlib.Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='nrl2730-test-') as tmp:
 for board in ['NRL_BOARD_NRL2730_RC','NRL_BOARD_BH4TDV_2900W']:
  out=str(pathlib.Path(tmp)/board)
  subprocess.run(['c++','-std=c++17','-DNRL_BOARD='+board,'-DNRL_CIV_CABLE_CONFIRMED=0','-Itests/rc_shims','-Isrc','tests/nrl2730_rc_test.cpp','src/app/driver/serial_port_config.cpp','src/app/driver/sci_serial.cpp','src/app/driver/vox.cpp','-o',out],cwd=root,check=True)
  subprocess.run([out],check=True)
  if board=='NRL_BOARD_NRL2730_RC':
   subprocess.run([out],env={**os.environ,'STALE_NVS':'1'},check=True)
   subprocess.run([out],env={**os.environ,'STALE_NVS':'1','STALE_DISABLED':'1'},check=True)

with tempfile.TemporaryDirectory(prefix='civ-transport-test-') as tmp:
 out=str(pathlib.Path(tmp)/'transport')
 subprocess.run(['c++','-std=c++17','-DNRL_BOARD=NRL_BOARD_BH4TDV','-DNRL_TEST_UART_TRANSPORT','-Itests/rc_shims','-Isrc','tests/civ_transport_test.cpp','src/app/driver/sci_serial.cpp','-o',out],cwd=root,check=True)
 subprocess.run([out],check=True)

with tempfile.TemporaryDirectory(prefix='civ-ready-test-') as tmp:
 out=str(pathlib.Path(tmp)/'ready')
 subprocess.run(['c++','-std=c++17','-DNRL_BOARD=NRL_BOARD_NRL2730_RC','-Itests/rc_shims','-Isrc','tests/nrl2730_civ_ready_test.cpp','src/app/driver/serial_port_config.cpp','src/app/driver/sci_serial.cpp','-o',out],cwd=root,check=True)
 subprocess.run([out],check=True)

# Reject flash before discovering a toolchain or touching a device.
result=subprocess.run(['python3',str(root/'scripts/build.py'),'nrl2730_rc','flash'],capture_output=True,text=True)
assert result.returncode==2 and 'local-build-only' in result.stdout, result.stdout
print('PASS local-only build target rejects flash')
