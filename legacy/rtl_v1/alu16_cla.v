`timescale 1ns/1ps
// ---------------------------
// 16-bit ALU with CLA adder
// ---------------------------
module alu16_cla (
    input  wire [15:0] a,
    input  wire [15:0] b,
    input  wire [3:0]  s,
    output reg  [15:0] yout,
    output reg         carry
);
    wire [15:0] addsub_res;
    wire        addsub_cout;
    wire        is_sub;

    assign is_sub = (s == 4'b0001);

    // Shared CLA-based add/sub unit
    cla16_addsub addsub_unit (
        .a(a),
        .b(b),
        .sub(is_sub),
        .sum(addsub_res),
        .cout(addsub_cout)
    );

    always @(*) begin
        yout    = 16'd0;
        carry   = 1'b0;

        case (s)
            4'b0000,
            4'b0001: begin // ADD / SUB
                yout  = addsub_res;
                carry = addsub_cout;
            end

            4'b0010: yout = a | b;
            4'b0011: yout = a & b;
            4'b0100: yout = a ^ b;
            4'b0101: yout = ~a;
            4'b0110: yout = ~b;

            4'b0111: yout = (a > b) ? 16'h0001 : 16'h0000;
            4'b1000: yout = (a < b) ? 16'h0001 : 16'h0000;

            4'b1001: begin
                yout  = a >> 1;
                carry = a[0];
            end

            4'b1010: begin
                yout  = b >> 1;
                carry = b[0];
            end

            4'b1011: begin
                if (b != 16'd0)
                    yout = a / b;
                else
                    yout = 16'd0;
            end

            4'b1100: yout = ~(a | b);
            4'b1101: yout = ~(a ^ b);
            4'b1110: yout = ~(a & b);

            4'b1111: begin
                yout = a * b;
            end

            default: begin
                yout  = 16'd0;
                carry = 1'b0;
            end
        endcase
    end
endmodule
