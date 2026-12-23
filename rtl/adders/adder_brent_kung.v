`timescale 1ns/1ps
// Parameterized Brent-Kung Parallel-Prefix Adder (up-sweep + down-sweep tree)
// Pads internally to next power of 2 (4/8/16/32) so non-power-of-2 widths (e.g. 24) are clean.
module adder_brent_kung #(
    parameter WIDTH = 16
) (
    input  wire [WIDTH-1:0] a,
    input  wire [WIDTH-1:0] b,
    input  wire             cin,
    output wire [WIDTH-1:0] sum,
    output wire             cout
);
    localparam integer STAGES = (WIDTH <= 4)  ? 2 :
                                (WIDTH <= 8)  ? 3 :
                                (WIDTH <= 16) ? 4 : 5;
    localparam integer W_PAD  = (1 << STAGES);

    wire [WIDTH-1:0] p_init;
    wire [WIDTH-1:0] g_init;

    /* verilator lint_off UNUSEDSIGNAL */
    /* verilator lint_off UNOPTFLAT */
    wire [W_PAD-1:0] p_up [0:STAGES];
    wire [W_PAD-1:0] g_up [0:STAGES];
    wire [W_PAD-1:0] p_dn [0:STAGES-1];
    wire [W_PAD-1:0] g_dn [0:STAGES-1];
    /* verilator lint_on UNOPTFLAT */
    /* verilator lint_on UNUSEDSIGNAL */

    wire [WIDTH:0] c;

    assign p_init = a ^ b;
    assign g_init = a & b;

    genvar i, l, d;
    generate
        for (i = 0; i < W_PAD; i = i + 1) begin : gen_pad
            if (i < WIDTH) begin : gen_active
                assign p_up[0][i] = p_init[i];
                assign g_up[0][i] = g_init[i];
            end else begin : gen_zero
                assign p_up[0][i] = 1'b0;
                assign g_up[0][i] = 1'b0;
            end
        end

        // Up-sweep reduction tree
        for (l = 0; l < STAGES; l = l + 1) begin : gen_upsweep
            localparam integer S_UP    = (1 << l);
            localparam integer STEP_UP = (2 * S_UP);
            for (i = 0; i < W_PAD; i = i + 1) begin : gen_up_bit
                if (((i + 1) % STEP_UP) == 0) begin : gen_up_op
                    assign g_up[l+1][i] = g_up[l][i] | (p_up[l][i] & g_up[l][i-S_UP]);
                    assign p_up[l+1][i] = p_up[l][i] & p_up[l][i-S_UP];
                end else begin : gen_up_pass
                    assign g_up[l+1][i] = g_up[l][i];
                    assign p_up[l+1][i] = p_up[l][i];
                end
            end
        end

        // Bridge up-sweep -> down-sweep
        assign p_dn[STAGES-1] = p_up[STAGES];
        assign g_dn[STAGES-1] = g_up[STAGES];

        // Down-sweep inverse tree: d runs STAGES-2 down to 0 via idx = 0 .. STAGES-2
        for (d = 0; d < STAGES - 1; d = d + 1) begin : gen_downsweep
            localparam integer LEV     = (STAGES - 2) - d;
            localparam integer S_DN    = (1 << LEV);
            localparam integer STEP_DN = (2 * S_DN);
            for (i = 0; i < W_PAD; i = i + 1) begin : gen_dn_bit
                if ((i >= S_DN) && (((i + 1) % STEP_DN) == S_DN) && (i > (STEP_DN - 1))) begin : gen_dn_op
                    assign g_dn[LEV][i] = g_dn[LEV+1][i] | (p_dn[LEV+1][i] & g_dn[LEV+1][i-S_DN]);
                    assign p_dn[LEV][i] = p_dn[LEV+1][i] & p_dn[LEV+1][i-S_DN];
                end else begin : gen_dn_pass
                    assign g_dn[LEV][i] = g_dn[LEV+1][i];
                    assign p_dn[LEV][i] = p_dn[LEV+1][i];
                end
            end
        end

        assign c[0] = cin;
        for (i = 0; i < WIDTH; i = i + 1) begin : gen_bk_sum
            assign c[i+1] = g_dn[0][i] | (p_dn[0][i] & cin);
            assign sum[i] = p_init[i] ^ c[i];
        end
    endgenerate

    assign cout = c[WIDTH];
endmodule
