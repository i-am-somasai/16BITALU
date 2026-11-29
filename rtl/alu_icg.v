`timescale 1ns/1ps
// Glitch-Free Integrated Clock Gating (ICG) Cell
// Behavioral negative-level-sensitive latch + AND gate by default for portable simulation
// and Verilator/Icarus/Yosys compatibility. Define USE_SKY130_ICG during physical synthesis
// to instantiate sky130_fd_sc_hd__dlclkp_1 directly.
module alu_icg (
    input  wire clk,
    input  wire en,
    input  wire te,
    output wire gclk
);
`ifdef USE_SKY130_ICG
    sky130_fd_sc_hd__dlclkp_1 u_dlclkp (
        .CLK  (clk),
        .GATE (en | te),
        .GCLK (gclk)
    );
`else
    reg en_lat;
    /* verilator lint_off LATCH */
    always @(*) begin
        if (!clk) begin
            en_lat = en | te;
        end
    end
    /* verilator lint_on LATCH */
    assign gclk = clk & en_lat;
`endif
endmodule
