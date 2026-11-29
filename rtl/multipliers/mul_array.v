`timescale 1ns/1ps
// Parameterized Baugh-Wooley Carry-Save Array Multiplier
// Supports unsigned (is_signed=0) and two's-complement signed (is_signed=1) multiplication.
// Outputs unmerged (sum_vec, carry_vec) for pipeline-friendly final CPA.
module mul_array #(
    parameter WIDTH = 16
) (
    input  wire [WIDTH-1:0]   a,
    input  wire [WIDTH-1:0]   b,
    input  wire               is_signed,
    output wire [2*WIDTH-1:0] sum_vec,
    output wire [2*WIDTH-1:0] carry_vec
);
    localparam integer W2 = 2 * WIDTH;

    wire [W2-1:0] pp_row [0:WIDTH-1];
    wire [W2-1:0] corr_row;
    wire [W2-1:0] acc_s [0:WIDTH-1];
    wire [W2-1:0] acc_c [0:WIDTH-1];

    genvar i, j;
    generate
        for (i = 0; i < WIDTH; i = i + 1) begin : gen_row
            for (j = 0; j < W2; j = j + 1) begin : gen_col
                if ((j >= i) && (j < (i + WIDTH))) begin : gen_pp
                    localparam integer B_IDX = j - i;
                    wire inv_bit;
                    assign inv_bit = is_signed & ((i == (WIDTH - 1)) ^ (B_IDX == (WIDTH - 1)));
                    assign pp_row[i][j] = (a[i] & b[B_IDX]) ^ inv_bit;
                end else begin : gen_zero
                    assign pp_row[i][j] = 1'b0;
                end
            end
        end

        // Baugh-Wooley constant correction: 2^WIDTH + 2^(2*WIDTH-1) when is_signed
        for (j = 0; j < W2; j = j + 1) begin : gen_corr
            if ((j == WIDTH) || (j == (W2 - 1))) begin : gen_corr_bit
                assign corr_row[j] = is_signed;
            end else begin : gen_corr_zero
                assign corr_row[j] = 1'b0;
            end
        end

        assign acc_s[0] = pp_row[0];
        assign acc_c[0] = corr_row;

        for (i = 1; i < WIDTH; i = i + 1) begin : gen_csa_chain
            wire [W2-1:0] s_prev = acc_s[i-1];
            wire [W2-1:0] c_prev = acc_c[i-1];
            wire [W2-1:0] r_cur  = pp_row[i];
            wire [W2-2:0] maj;

            assign acc_s[i] = s_prev ^ c_prev ^ r_cur;
            assign maj      = (s_prev[W2-2:0] & c_prev[W2-2:0]) |
                              (c_prev[W2-2:0] & r_cur[W2-2:0])  |
                              (s_prev[W2-2:0] & r_cur[W2-2:0]);
            assign acc_c[i] = {maj, 1'b0};
        end
    endgenerate

    assign sum_vec   = acc_s[WIDTH-1];
    assign carry_vec = acc_c[WIDTH-1];
endmodule
