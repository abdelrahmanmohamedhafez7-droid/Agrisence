# Independent window A/B controllers
Same proposed localstate vocabulary as pump but separate resource/state/journal/current
command/correlation. Exact vent_v1:[farm,plot,a|b]; nolegacy/defaultwindow,both-window
alias,servoangle or pump_stop senttowindow. Actual set_state takes desired_state open/closed.

Desiredstate,issuedabstractsignal,and observedposition remain distinct. Unknownposition
staysunknown; syntheticfeedback predicate in tests is not commissioned physicalfeedback.
Onewindowfault doesnot overwrite otherstate/position/receipt. Need approved actual
feedback,mechanism/load/travel/endlimits before motioneligibility. NoPWM/degree/traveltime
or cutoffpolarity supplied. Unknown/lostfeedback blocksnew and requires localprotection
if possiblymoving. Do NOT assumeclosingisalwayssafe. Actual inhibit/stop behavior must
come from approvedhardwaredesign,not a newF01command. Tablelistsproposedtransitions
and actualmockscenarios; postrestart motionnever automatically resumed.
