`timescale 1ns/1ps

// Formal Equivalence Top: proves all 5 adder architectures equal a + b + cin
module equiv_adders #(
    parameter WIDTH = 16
) (
    input  wire [WIDTH-1:0] a,
    input  wire [WIDTH-1:0] b,
    input  wire             cin
);
    wire [WIDTH-1:0] s_rca, s_cla, s_csel, s_ks, s_bk;
    wire             c_rca, c_cla, c_csel, c_ks, c_bk;
    wire [WIDTH:0]   ref_sum = {1'b0, a} + {1'b0, b} + {{WIDTH{1'b0}}, cin};

    adder_ripple      #(.WIDTH(WIDTH)) u_rca  (.a(a), .b(b), .cin(cin), .sum(s_rca),  .cout(c_rca));
    adder_cla         #(.WIDTH(WIDTH)) u_cla  (.a(a), .b(b), .cin(cin), .sum(s_cla),  .cout(c_cla));
    adder_csel        #(.WIDTH(WIDTH)) u_csel (.a(a), .b(b), .cin(cin), .sum(s_csel), .cout(c_csel));
    adder_kogge_stone #(.WIDTH(WIDTH)) u_ks   (.a(a), .b(b), .cin(cin), .sum(s_ks),   .cout(c_ks));
    adder_brent_kung  #(.WIDTH(WIDTH)) u_bk   (.a(a), .b(b), .cin(cin), .sum(s_bk),   .cout(c_bk));

    always @(*) begin
        assert({c_rca,  s_rca}  == ref_sum);
        assert({c_cla,  s_cla}  == ref_sum);
        assert({c_csel, s_csel} == ref_sum);
        assert({c_ks,   s_ks}   == ref_sum);
        assert({c_bk,   s_bk}   == ref_sum);
    end
endmodule
