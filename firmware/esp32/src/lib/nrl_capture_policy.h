#pragma once
// Receive monitoring opens only the network capture gate, never radio PTT.
inline bool NrlCaptureGateAllowed(bool receive_monitor, bool radio_ptt, bool normal_gate)
{
    return receive_monitor ? !radio_ptt : normal_gate;
}
