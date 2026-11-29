`timescale 1ns/1ps
// ----------------------------------------
// Low-power 16-bit ALU with synchronous reset & operand isolation
// ----------------------------------------
module alu16_lp (
    input  wire        clk,
    input  wire        rst_n, // active-low synchronous reset
    input  wire        en,    // enable (operand isolation + register enable)
    input  wire [15:0] a,
    input  wire [15:0] b,
    input  wire [3:0]  s,
    output reg  [15:0] yout,
    output reg         carry
);
    wire [15:0] a_iso;
    wire [15:0] b_iso;
    wire [3:0]  s_iso;
    wire [15:0] y_comb;
    wire        c_comb;

    // Operand isolation prevents combinational toggling when en == 0
    assign a_iso = en ? a : 16'd0;
    assign b_iso = en ? b : 16'd0;
    assign s_iso = en ? s : 4'd0;

    // Use the ripple ALU as combinational core
    alu16_ripple core (
        .a(a_iso),
        .b(b_iso),
        .s(s_iso),
        .yout(y_comb),
        .carry(c_comb)
    );

    always @(posedge clk) begin
        if (!rst_n) begin
            yout  <= 16'd0;
            carry <= 1'b0;
        end else if (en) begin
            yout  <= y_comb;
            carry <= c_comb;
        end
    end
endmodule
