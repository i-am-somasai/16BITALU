`timescale 1ns/1ps
// Parameterized Kogge-Stone Parallel-Prefix Adder (supports WIDTH up to 32)
module adder_kogge_stone #(
    parameter WIDTH = 16
) (
    input  wire [WIDTH-1:0] a,
    input  wire [WIDTH-1:0] b,
    input  wire             cin,
    output wire [WIDTH-1:0] sum,
    output wire             cout
);
    localparam integer STAGES = (WIDTH <= 2)  ? 1 :
                                (WIDTH <= 4)  ? 2 :
                                (WIDTH <= 8)  ? 3 :
                                (WIDTH <= 16) ? 4 : 5;

    wire [WIDTH-1:0] p_init;
    wire [WIDTH-1:0] g_init;
    /* verilator lint_off UNOPTFLAT */
    wire [WIDTH-1:0] p_lvl [0:STAGES];
    wire [WIDTH-1:0] g_lvl [0:STAGES];
    /* verilator lint_on UNOPTFLAT */
    wire [WIDTH:0]   c;

    assign p_init   = a ^ b;
    assign g_init   = a & b;
    assign p_lvl[0] = p_init;
    assign g_lvl[0] = g_init;

    genvar s, i;
    generate
        for (s = 0; s < STAGES; s = s + 1) begin : gen_ks_stage
            localparam integer STRIDE = (1 << s);
            for (i = 0; i < WIDTH; i = i + 1) begin : gen_ks_bit
                if (i < STRIDE) begin : gen_pass
                    assign g_lvl[s+1][i] = g_lvl[s][i];
                    assign p_lvl[s+1][i] = p_lvl[s][i];
                end else begin : gen_prefix
                    assign g_lvl[s+1][i] = g_lvl[s][i] | (p_lvl[s][i] & g_lvl[s][i-STRIDE]);
                    assign p_lvl[s+1][i] = p_lvl[s][i] & p_lvl[s][i-STRIDE];
                end
            end
        end

        assign c[0] = cin;
        for (i = 0; i < WIDTH; i = i + 1) begin : gen_sum
            assign c[i+1] = g_lvl[STAGES][i] | (p_lvl[STAGES][i] & cin);
            assign sum[i] = p_init[i] ^ c[i];
        end
    endgenerate

    assign cout = c[WIDTH];
endmodule
