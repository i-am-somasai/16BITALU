`timescale 1ns/1ps
`ifndef SWEEP_WIDTH
  `define SWEEP_WIDTH 16
`endif
`ifndef SWEEP_ADDER
  `define SWEEP_ADDER 1
`endif
`ifndef SWEEP_MUL
  `define SWEEP_MUL 0
`endif
`ifndef SWEEP_PIPE
  `define SWEEP_PIPE 0
`endif
`ifndef SWEEP_LP
  `define SWEEP_LP 0
`endif

module alu_sweep_top (
    input  wire                     clk,
    input  wire                     rst_n,
    input  wire                     en,
    input  wire                     test_mode,
    input  wire [`SWEEP_WIDTH-1:0]  a,
    input  wire [`SWEEP_WIDTH-1:0]  b,
    input  wire [4:0]               opcode,
    input  wire                     carry_in,
    output wire [`SWEEP_WIDTH-1:0]  result,
    output wire [`SWEEP_WIDTH-1:0]  result_hi,
    output wire [4:0]               flags,
    output wire                     valid_out
);
    alu_top #(
        .WIDTH      (`SWEEP_WIDTH),
        .ADDER_ARCH (`SWEEP_ADDER),
        .MUL_ARCH   (`SWEEP_MUL),
        .PIPELINE   (`SWEEP_PIPE),
        .LOW_POWER  (`SWEEP_LP)
    ) u_core (
        .clk       (clk),
        .rst_n     (rst_n),
        .en        (en),
        .test_mode (test_mode),
        .a         (a),
        .b         (b),
        .opcode    (opcode),
        .carry_in  (carry_in),
        .result    (result),
        .result_hi (result_hi),
        .flags     (flags),
        .valid_out (valid_out)
    );
endmodule
