`timescale 1ns/1ps
`include "alu_defines.vh"

// Shared ALU Result Multiplexer and Status Flag Generator
// Computes {P, V, C, N, Z} consistently for both 1-stage and 2-stage pipelines.
module alu_result_mux #(
    parameter WIDTH   = 16,
    parameter HAS_MUL = 1
) (
    input  wire [4:0]         opcode,
    input  wire [WIDTH-1:0]   add_sum,
    input  wire               add_cout,
    input  wire               add_ovf,
    input  wire [WIDTH-1:0]   sh_y,
    input  wire               sh_carry,
    input  wire [WIDTH-1:0]   logic_y,
    input  wire [2*WIDTH-1:0] mul_prod,
    output reg  [WIDTH-1:0]   result,
    output reg  [WIDTH-1:0]   result_hi,
    output reg  [4:0]         flags
);
    localparam [WIDTH-1:0] ZERO_W = {WIDTH{1'b0}};
    localparam             ZERO_P = ~^(ZERO_W);

    /* verilator lint_off UNUSEDSIGNAL */
    wire _unused_mul_when_disabled = (HAS_MUL != 0) ? 1'b0 : |mul_prod;
    /* verilator lint_on UNUSEDSIGNAL */

    always @(*) begin
        result    = ZERO_W;
        result_hi = ZERO_W;
        flags     = 5'd0;

        case (opcode)
            `OP_NOP: begin
                result         = ZERO_W;
                flags[`FLAG_Z] = 1'b1;
                flags[`FLAG_N] = 1'b0;
                flags[`FLAG_C] = 1'b0;
                flags[`FLAG_V] = 1'b0;
                flags[`FLAG_P] = ZERO_P;
            end
            `OP_ADD, `OP_SUB, `OP_ADC, `OP_SBC,
            `OP_INC, `OP_DEC, `OP_NEG: begin
                result         = add_sum;
                flags[`FLAG_Z] = (add_sum == ZERO_W);
                flags[`FLAG_N] = add_sum[WIDTH-1];
                flags[`FLAG_C] = add_cout;
                flags[`FLAG_V] = add_ovf;
                flags[`FLAG_P] = ~^add_sum;
            end
            `OP_CMP: begin
                result         = ZERO_W;
                flags[`FLAG_Z] = (add_sum == ZERO_W);
                flags[`FLAG_N] = add_sum[WIDTH-1];
                flags[`FLAG_C] = add_cout;
                flags[`FLAG_V] = add_ovf;
                flags[`FLAG_P] = ~^add_sum;
            end
            `OP_SLL, `OP_SRL, `OP_SRA, `OP_ROL, `OP_ROR: begin
                result         = sh_y;
                flags[`FLAG_Z] = (sh_y == ZERO_W);
                flags[`FLAG_N] = sh_y[WIDTH-1];
                flags[`FLAG_C] = sh_carry;
                flags[`FLAG_V] = 1'b0;
                flags[`FLAG_P] = ~^sh_y;
            end
            `OP_MUL: begin
                if (HAS_MUL == 0) begin
                    result         = ZERO_W;
                    result_hi      = ZERO_W;
                    flags[`FLAG_Z] = 1'b1;
                    flags[`FLAG_N] = 1'b0;
                    flags[`FLAG_C] = 1'b0;
                    flags[`FLAG_V] = 1'b0;
                    flags[`FLAG_P] = ZERO_P;
                end else begin
                    result         = mul_prod[WIDTH-1:0];
                    result_hi      = mul_prod[2*WIDTH-1:WIDTH];
                    flags[`FLAG_Z] = (mul_prod == {2*WIDTH{1'b0}});
                    flags[`FLAG_N] = mul_prod[2*WIDTH-1];
                    flags[`FLAG_C] = |mul_prod[2*WIDTH-1:WIDTH];
                    flags[`FLAG_V] = |mul_prod[2*WIDTH-1:WIDTH];
                    flags[`FLAG_P] = ~^mul_prod[WIDTH-1:0];
                end
            end
            `OP_MULS: begin
                if (HAS_MUL == 0) begin
                    result         = ZERO_W;
                    result_hi      = ZERO_W;
                    flags[`FLAG_Z] = 1'b1;
                    flags[`FLAG_N] = 1'b0;
                    flags[`FLAG_C] = 1'b0;
                    flags[`FLAG_V] = 1'b0;
                    flags[`FLAG_P] = ZERO_P;
                end else begin
                    result         = mul_prod[WIDTH-1:0];
                    result_hi      = mul_prod[2*WIDTH-1:WIDTH];
                    flags[`FLAG_Z] = (mul_prod == {2*WIDTH{1'b0}});
                    flags[`FLAG_N] = mul_prod[2*WIDTH-1];
                    flags[`FLAG_C] = 1'b0;
                    flags[`FLAG_V] = (mul_prod[2*WIDTH-1:WIDTH] != {WIDTH{mul_prod[WIDTH-1]}});
                    flags[`FLAG_P] = ~^mul_prod[WIDTH-1:0];
                end
            end
            `OP_AND, `OP_OR, `OP_XOR, `OP_NOT, `OP_NAND,
            `OP_NOR, `OP_XNOR, `OP_PASSB,
            `OP_MINU, `OP_MAXU, `OP_MINS, `OP_MAXS: begin
                result         = logic_y;
                flags[`FLAG_Z] = (logic_y == ZERO_W);
                flags[`FLAG_N] = logic_y[WIDTH-1];
                flags[`FLAG_C] = 1'b0;
                flags[`FLAG_V] = 1'b0;
                flags[`FLAG_P] = ~^logic_y;
            end
            default: begin
                result         = ZERO_W;
                flags[`FLAG_Z] = 1'b1;
                flags[`FLAG_N] = 1'b0;
                flags[`FLAG_C] = 1'b0;
                flags[`FLAG_V] = 1'b0;
                flags[`FLAG_P] = ZERO_P;
            end
        endcase
    end
endmodule
