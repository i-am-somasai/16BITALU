`timescale 1ns/1ps
`include "alu_defines.vh"

module alu16_pipe_top (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        en,
    input  wire        test_mode,
    input  wire [15:0] a,
    input  wire [15:0] b,
    input  wire [4:0]  opcode,
    input  wire        carry_in,
    output wire [15:0] result,
    output wire [15:0] result_hi,
    output wire [4:0]  flags,
    output wire        valid_out
);
    alu_top #(
        .WIDTH      (16),
        .ADDER_ARCH (`ADDER_KOGGE_STONE),
        .MUL_ARCH   (`MUL_WALLACE),
        .PIPELINE   (1),
        .LOW_POWER  (0)
    ) u_core (
        .clk(clk), .rst_n(rst_n), .en(en), .test_mode(test_mode),
        .a(a), .b(b), .opcode(opcode), .carry_in(carry_in),
        .result(result), .result_hi(result_hi), .flags(flags), .valid_out(valid_out)
    );
endmodule
