`timescale 1ns/1ps
// Parameterized Carry-Select Adder (4-bit blocks)
// Block 0 computes directly with cin; blocks 1..NBLK-1 compute speculative 0/1 carries in parallel.
module adder_csel #(
    parameter WIDTH = 16
) (
    input  wire [WIDTH-1:0] a,
    input  wire [WIDTH-1:0] b,
    input  wire             cin,
    output wire [WIDTH-1:0] sum,
    output wire             cout
);
    localparam integer NBLK = WIDTH / 4;
    /* verilator lint_off UNOPTFLAT */
    wire [NBLK:0] blk_c;
    /* verilator lint_on UNOPTFLAT */
    assign blk_c[0] = cin;

    genvar i;
    generate
        for (i = 0; i < NBLK; i = i + 1) begin : gen_csel_blk
            if (i == 0) begin : gen_blk0
                adder_ripple #(.WIDTH(4)) u_rca0 (
                    .a    (a[3:0]),
                    .b    (b[3:0]),
                    .cin  (blk_c[0]),
                    .sum  (sum[3:0]),
                    .cout (blk_c[1])
                );
            end else begin : gen_blk_spec
                wire [3:0] sum0, sum1;
                wire       c0, c1;

                adder_ripple #(.WIDTH(4)) u_rca_c0 (
                    .a    (a[4*i +: 4]),
                    .b    (b[4*i +: 4]),
                    .cin  (1'b0),
                    .sum  (sum0),
                    .cout (c0)
                );
                adder_ripple #(.WIDTH(4)) u_rca_c1 (
                    .a    (a[4*i +: 4]),
                    .b    (b[4*i +: 4]),
                    .cin  (1'b1),
                    .sum  (sum1),
                    .cout (c1)
                );

                assign sum[4*i +: 4] = blk_c[i] ? sum1 : sum0;
                assign blk_c[i+1]    = blk_c[i] ? c1   : c0;
            end
        end
    endgenerate

    assign cout = blk_c[NBLK];
endmodule
