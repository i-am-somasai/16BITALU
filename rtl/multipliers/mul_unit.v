`timescale 1ns/1ps
`include "alu_defines.vh"

// Parameterized Multiplier Wrapper
// Exposes both unmerged CSA vectors (sum_vec, carry_vec) for 2-stage pipelining
// and the merged full product (prod = sum_vec + carry_vec) for 1-stage operation.
module mul_unit #(
    parameter WIDTH    = 16,
    parameter MUL_ARCH = `MUL_WALLACE
) (
    input  wire [WIDTH-1:0]   a,
    input  wire [WIDTH-1:0]   b,
    input  wire               is_signed,
    output wire [2*WIDTH-1:0] sum_vec,
    output wire [2*WIDTH-1:0] carry_vec,
    output wire [2*WIDTH-1:0] prod
);
    generate
        if (MUL_ARCH == `MUL_NONE) begin : gen_none
            /* verilator lint_off UNUSEDSIGNAL */
            wire _unused_mul_inputs = &{1'b0, a, b, is_signed};
            /* verilator lint_on UNUSEDSIGNAL */
            assign sum_vec   = {2*WIDTH{1'b0}};
            assign carry_vec = {2*WIDTH{1'b0}};
            assign prod      = {2*WIDTH{1'b0}};
        end else if (MUL_ARCH == `MUL_ARRAY) begin : gen_array
            mul_array #(.WIDTH(WIDTH)) u_mul (
                .a(a), .b(b), .is_signed(is_signed),
                .sum_vec(sum_vec), .carry_vec(carry_vec)
            );
            assign prod = sum_vec + carry_vec;
        end else if (MUL_ARCH == `MUL_WALLACE) begin : gen_wallace
            mul_wallace #(.WIDTH(WIDTH)) u_mul (
                .a(a), .b(b), .is_signed(is_signed),
                .sum_vec(sum_vec), .carry_vec(carry_vec)
            );
            assign prod = sum_vec + carry_vec;
        end else begin : gen_booth
            mul_booth #(.WIDTH(WIDTH)) u_mul (
                .a(a), .b(b), .is_signed(is_signed),
                .sum_vec(sum_vec), .carry_vec(carry_vec)
            );
            assign prod = sum_vec + carry_vec;
        end
    endgenerate
endmodule
