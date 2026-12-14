# Qualified team review — all items OPEN, not operation permission
- [ ] Exact board revisions, pinout/manual/netlist and wiring photo correspondence.
- [ ] Both controllers' supplies, logic levels, shared/reference grounds and isolation.
- [ ] Boot/strapping/reset GPIO behavior and approved inactive outputs; no blanket safe-low.
- [ ] ADC range/reference and ADC/WiFi coexistence on actual board/framework.
- [ ] I2C bus/address/pull-up and RS485 transceiver/termination/polarity/manual compatibility.
- [ ] Independent actuator power; actual load/inrush/thermal and converter/supply margin.
- [ ] Appropriate fuse/cutoff/isolation/suppression evidence and failure handling; qualified
      specialist determines ratings. No high-current assumption from breadboard capability.
- [ ] Pump dry-run/flow faults/cutoff and reviewed hydraulic/hose/leak arrangement.
- [ ] Both windows independently: travel/load/mounting, obstruction/end limits and actual
      feedback. PWM/desired angle is NOT measured physical position.
- [ ] No assumed SG90 torque or supply adequacy; actual reviewed mechanical evidence.
- [ ] Camera mount/framing/focus/lighting/power/PSRAM and programming logic compatibility.
- [ ] Watchdog/brownout/power-loss startup cannot energize or resume an old operation.
- [ ] Outputs-disconnected bench plan and specific staged human authorization for any later test.
- [ ] Signed specialist review, unresolved exceptions and owner acceptance scope.
No numeric rating/threshold/pin/register/coefficient is approved here. All physical gates OPEN.
