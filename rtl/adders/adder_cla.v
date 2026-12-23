`timescale 1ns/1ps
// Parameterized Hierarchical Carry-Lookahead Adder (4-bit blocks + super-group lookahead)
// Supports WIDTH divisible by 4 up to 32 (4, 8, 12, 16, 20, 24, 28, 32).
module adder_cla #(
    parameter WIDTH = 16
) (
    input  wire [WIDTH-1:0] a,
    input  wire [WIDTH-1:0] b,
    input  wire             cin,
    output wire [WIDTH-1:0] sum,
    output wire             cout
);
    localparam integer NBLK = WIDTH / 4;
    localparam integer NSUP = (NBLK + 3) / 4; // 1 for <=16b, 2 for 20..32b

    wire [NBLK-1:0] grp_p;
    wire [NBLK-1:0] grp_g;
    wire [NBLK:0]   blk_c;
    wire [NSUP-1:0] sup_p;
    wire [NSUP-1:0] sup_g;
    /* verilator lint_off UNOPTFLAT */
    wire [NSUP:0]   sup_c;
    /* verilator lint_on UNOPTFLAT */

    assign sup_c[0] = cin;
    assign blk_c[0] = cin;

    genvar i, sg;
    generate
        for (i = 0; i < NBLK; i = i + 1) begin : gen_cla4
            adder_cla4 u_blk (
                .a     (a[4*i +: 4]),
                .b     (b[4*i +: 4]),
                .cin   (blk_c[i]),
                .sum   (sum[4*i +: 4]),
                .grp_p (grp_p[i]),
                .grp_g (grp_g[i])
            );
        end

        for (sg = 0; sg < NSUP; sg = sg + 1) begin : gen_super
            localparam integer BASE = sg * 4;
            localparam integer REM  = NBLK - BASE;
            localparam integer CNT  = (REM >= 4) ? 4 : REM;

            if (CNT == 1) begin : gen_c1
                assign blk_c[BASE+1] = grp_g[BASE] | (grp_p[BASE] & sup_c[sg]);
                assign sup_p[sg] = grp_p[BASE];
                assign sup_g[sg] = grp_g[BASE];
            end else if (CNT == 2) begin : gen_c2
                assign blk_c[BASE+1] = grp_g[BASE]   | (grp_p[BASE] & sup_c[sg]);
                assign blk_c[BASE+2] = grp_g[BASE+1] | (grp_p[BASE+1] & grp_g[BASE]) |
                                                       (grp_p[BASE+1] & grp_p[BASE] & sup_c[sg]);
                assign sup_p[sg] = grp_p[BASE+1] & grp_p[BASE];
                assign sup_g[sg] = grp_g[BASE+1] | (grp_p[BASE+1] & grp_g[BASE]);
            end else if (CNT == 3) begin : gen_c3
                assign blk_c[BASE+1] = grp_g[BASE]   | (grp_p[BASE] & sup_c[sg]);
                assign blk_c[BASE+2] = grp_g[BASE+1] | (grp_p[BASE+1] & grp_g[BASE]) |
                                                       (grp_p[BASE+1] & grp_p[BASE] & sup_c[sg]);
                assign blk_c[BASE+3] = grp_g[BASE+2] | (grp_p[BASE+2] & grp_g[BASE+1]) |
                                                       (grp_p[BASE+2] & grp_p[BASE+1] & grp_g[BASE]) |
                                                       (grp_p[BASE+2] & grp_p[BASE+1] & grp_p[BASE] & sup_c[sg]);
                assign sup_p[sg] = grp_p[BASE+2] & grp_p[BASE+1] & grp_p[BASE];
                assign sup_g[sg] = grp_g[BASE+2] | (grp_p[BASE+2] & grp_g[BASE+1]) |
                                                   (grp_p[BASE+2] & grp_p[BASE+1] & grp_g[BASE]);
            end else begin : gen_c4
                assign blk_c[BASE+1] = grp_g[BASE]   | (grp_p[BASE] & sup_c[sg]);
                assign blk_c[BASE+2] = grp_g[BASE+1] | (grp_p[BASE+1] & grp_g[BASE]) |
                                                       (grp_p[BASE+1] & grp_p[BASE] & sup_c[sg]);
                assign blk_c[BASE+3] = grp_g[BASE+2] | (grp_p[BASE+2] & grp_g[BASE+1]) |
                                                       (grp_p[BASE+2] & grp_p[BASE+1] & grp_g[BASE]) |
                                                       (grp_p[BASE+2] & grp_p[BASE+1] & grp_p[BASE] & sup_c[sg]);
                assign blk_c[BASE+4] = grp_g[BASE+3] | (grp_p[BASE+3] & grp_g[BASE+2]) |
                                                       (grp_p[BASE+3] & grp_p[BASE+2] & grp_g[BASE+1]) |
                                                       (grp_p[BASE+3] & grp_p[BASE+2] & grp_p[BASE+1] & grp_g[BASE]) |
                                                       (grp_p[BASE+3] & grp_p[BASE+2] & grp_p[BASE+1] & grp_p[BASE] & sup_c[sg]);
                assign sup_p[sg] = grp_p[BASE+3] & grp_p[BASE+2] & grp_p[BASE+1] & grp_p[BASE];
                assign sup_g[sg] = grp_g[BASE+3] | (grp_p[BASE+3] & grp_g[BASE+2]) |
                                                   (grp_p[BASE+3] & grp_p[BASE+2] & grp_g[BASE+1]) |
                                                   (grp_p[BASE+3] & grp_p[BASE+2] & grp_p[BASE+1] & grp_g[BASE]);
            end

            assign sup_c[sg+1] = sup_g[sg] | (sup_p[sg] & sup_c[sg]);
        end
    endgenerate

    /* verilator lint_off UNUSEDSIGNAL */
    wire unused_sup_c = sup_c[NSUP];
    /* verilator lint_on UNUSEDSIGNAL */

    assign cout = blk_c[NBLK];
endmodule
