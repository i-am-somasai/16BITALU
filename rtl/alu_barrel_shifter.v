`timescale 1ns/1ps
`include "alu_defines.vh"

// Parameterized Logarithmic Barrel Shifter & Rotator
// Supports SLL, SRL, SRA, ROL, ROR across WIDTH = 8, 16, 24, 32.
// Handles out-of-range shift amounts (b >= WIDTH) deterministically.
module alu_barrel_shifter #(
    parameter WIDTH = 16
) (
    input  wire [WIDTH-1:0] a,
    input  wire [WIDTH-1:0] b,
    input  wire [4:0]       opcode,
    output reg  [WIDTH-1:0] y,
    output reg              shift_carry
);
    localparam integer SHAMT_W = (WIDTH <= 8) ? 3 : (WIDTH <= 16) ? 4 : 5;
    localparam integer STAGES  = SHAMT_W;

    wire [SHAMT_W-1:0] b_low;
    wire               b_ge_width;
    wire               b_eq_width;
    wire               is_arith;
    wire               is_rot;
    wire               is_left;
    wire               fill_bit;

    assign b_low      = b[SHAMT_W-1:0];
    generate
        if (WIDTH == 32) begin : gen_cmp32
            assign b_ge_width = (b >= 32'd32);
            assign b_eq_width = (b == 32'd32);
        end else begin : gen_cmp_lt32
            wire [31:0] b_ext32 = {{(32-WIDTH){1'b0}}, b};
            assign b_ge_width = (b_ext32 >= WIDTH);
            assign b_eq_width = (b_ext32 == WIDTH);
        end
    endgenerate
    assign is_arith   = (opcode == `OP_SRA);
    assign is_rot     = (opcode == `OP_ROL) || (opcode == `OP_ROR);
    assign is_left    = (opcode == `OP_SLL) || (opcode == `OP_ROL);
    assign fill_bit   = is_arith ? a[WIDTH-1] : 1'b0;

    wire [SHAMT_W-1:0] rot_amt;
    generate
        if (WIDTH == 24) begin : gen_rot24
            assign rot_amt = (b_low >= 5'd24) ? (b_low - 5'd24) : b_low;
        end else begin : gen_rot_pow2
            assign rot_amt = b_low;
        end
    endgenerate

    wire [SHAMT_W-1:0] shamt_eff;
    assign shamt_eff = is_rot ? rot_amt : (b_ge_width ? {SHAMT_W{1'b0}} : b_low);

    /* verilator lint_off UNUSEDSIGNAL */
    wire [WIDTH:0] sll_carry_ext = ({1'b0, a} << shamt_eff);
    wire [WIDTH:0] srl_carry_ext = ({a, 1'b0} >> shamt_eff);
    /* verilator lint_on UNUSEDSIGNAL */

    reg [WIDTH-1:0] stage_vec;
    reg [WIDTH-1:0] next_vec;
    integer s;
    integer dist_s;
    integer idx;

    always @(*) begin
        stage_vec   = a;
        next_vec    = {WIDTH{1'b0}};
        y           = {WIDTH{1'b0}};
        shift_carry = 1'b0;

        for (s = 0; s < STAGES; s = s + 1) begin
            dist_s = (1 << s);
            if (shamt_eff[s]) begin
                for (idx = 0; idx < WIDTH; idx = idx + 1) begin
                    if (is_left) begin
                        if (idx >= dist_s)
                            next_vec[idx] = stage_vec[idx - dist_s];
                        else if (is_rot)
                            next_vec[idx] = stage_vec[WIDTH - dist_s + idx];
                        else
                            next_vec[idx] = 1'b0;
                    end else begin
                        if ((idx + dist_s) < WIDTH)
                            next_vec[idx] = stage_vec[idx + dist_s];
                        else if (is_rot)
                            next_vec[idx] = stage_vec[idx + dist_s - WIDTH];
                        else
                            next_vec[idx] = fill_bit;
                    end
                end
                stage_vec = next_vec;
            end
        end

        if (!is_rot && b_ge_width) begin
            y = {WIDTH{fill_bit}};
            if (opcode == `OP_SLL)
                shift_carry = b_eq_width ? a[0] : 1'b0;
            else if (opcode == `OP_SRL)
                shift_carry = b_eq_width ? a[WIDTH-1] : 1'b0;
            else
                shift_carry = a[WIDTH-1];
        end else begin
            y = stage_vec;
            if (shamt_eff == {SHAMT_W{1'b0}}) begin
                shift_carry = 1'b0;
            end else if (opcode == `OP_SLL) begin
                shift_carry = sll_carry_ext[WIDTH];
            end else if ((opcode == `OP_SRL) || (opcode == `OP_SRA)) begin
                shift_carry = srl_carry_ext[0];
            end else if (opcode == `OP_ROL) begin
                shift_carry = stage_vec[0];
            end else begin
                shift_carry = stage_vec[WIDTH-1];
            end
        end
    end
endmodule
