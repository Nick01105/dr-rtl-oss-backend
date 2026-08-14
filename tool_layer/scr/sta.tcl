# OSS timing/power (OpenSTA 2.4.0) — full per-endpoint path report.
read_liberty LIB
read_verilog NETLIST
link_design TOP
create_clock -name clk -period CLK_PERIOD [get_ports CLK_PORT]
set_output_delay 0.0 -clock clk [all_outputs]
# -unconstrained + high counts so every endpoint is reported, MET and VIOLATED.
report_checks -path_delay max -group_count 100000 -endpoint_count 1 -slack_max 1e30 -unconstrained > TIMING_RPT
catch { set_power_activity -global -activity 0.1 -duty 0.5 }
catch { report_power > POWER_RPT }
