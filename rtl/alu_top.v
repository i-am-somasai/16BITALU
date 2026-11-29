`timescale 1ns/1ps
`include "alu_defines.vh"

// Parameterized Parameter-Configurable ALU Top-Level
// - WIDTH      : 8, 16, 24, 32 (must be even and divisible by 4)
// - ADDER_ARCH : 0=Ripple, 1=CLA, 2=Carry-Select, 3=Kogge-Stone, 4=Brent-Kung
// - MUL_ARCH   : 0=None, 1=Array, 2=Wallace, 3=Radix-4 Booth
// - PIPELINE   : 0=1-cycle execution (in_reg -> comb -> out_reg), 1=2-stage exec pipeline
// - LOW_POWER  : 0=Standard, 1=Operation-aware operand isolation + latch-based ICG gating
module alu_top #(
    parameter WIDTH      = 16,
    parameter ADDER_ARCH = `ADDER_CLA,
    parameter MUL_ARCH   = `MUL_WALLACE,
    parameter PIPELINE   = 0,
    parameter LOW_POWER  = 0
) (
    input  wire             clk,
    input  wire             rst_n,      // active-low synchronous reset
    input  wire             en,         // input valid / clock-gating enable
    input  wire             test_mode,  // DFT scan bypass for ICG (0 in normal operation)
    input  wire [WIDTH-1:0] a,
    input  wire [WIDTH-1:0] b,
    input  wire [4:0]       opcode,
    input  wire             carry_in,
    output reg  [WIDTH-1:0] result,
    output reg  [WIDTH-1:0] result_hi,
    output reg  [4:0]       flags,      // {P, V, C, N, Z}
    output reg              valid_out
);
    localparam integer HALF    = WIDTH / 2;
    localparam integer HAS_MUL = (MUL_ARCH != `MUL_NONE) ? 1 : 0;
    localparam [WIDTH-1:0] ONE_VAL = {{(WIDTH-1){1'b0}}, 1'b1};

    // -------------------------------------------------------------------------
    // Clock gating (ICG) when LOW_POWER != 0
    // -------------------------------------------------------------------------
    wire gclk_in;
    wire gclk_out;
    wire valid_stage_out;

    reg [WIDTH-1:0] a_q;
    reg [WIDTH-1:0] b_q;
    reg [4:0]       op_q;
    reg             cin_q;
    reg             valid_s1;

    generate
        if (LOW_POWER != 0) begin : gen_lp_icg
            alu_icg u_icg_in (
                .clk  (clk),
                .en   (en | (~rst_n)),
                .te   (test_mode),
                .gclk (gclk_in)
            );
            alu_icg u_icg_out (
                .clk  (clk),
                .en   (valid_stage_out | (~rst_n)),
                .te   (test_mode),
                .gclk (gclk_out)
            );
        end else begin : gen_nolp_clk
            /* verilator lint_off UNUSEDSIGNAL */
            wire _unused_te = test_mode;
            /* verilator lint_on UNUSEDSIGNAL */
            assign gclk_in  = clk;
            assign gclk_out = clk;
        end
    endgenerate

    // Input stage registers
    always @(posedge gclk_in) begin
        if (!rst_n) begin
            a_q   <= {WIDTH{1'b0}};
            b_q   <= {WIDTH{1'b0}};
            op_q  <= `OP_NOP;
            cin_q <= 1'b0;
        end else if (en) begin
            a_q   <= a;
            b_q   <= b;
            op_q  <= opcode;
            cin_q <= carry_in;
        end
    end

    // Valid tracking runs on ungated clock so valid_out clears cleanly when en=0
    always @(posedge clk) begin
        if (!rst_n)
            valid_s1 <= 1'b0;
        else
            valid_s1 <= en;
    end

    // -------------------------------------------------------------------------
    // Operand Isolation (idle + operation-aware functional-unit gating)
    // -------------------------------------------------------------------------
    wire             lp_active;
    wire [WIDTH-1:0] a_iso;
    wire [WIDTH-1:0] b_iso;
    wire [4:0]       op_iso;
    wire             cin_iso;

    assign lp_active = (LOW_POWER != 0) ? valid_s1 : 1'b1;
    assign a_iso     = lp_active ? a_q   : {WIDTH{1'b0}};
    assign b_iso     = lp_active ? b_q   : {WIDTH{1'b0}};
    assign op_iso    = lp_active ? op_q  : `OP_NOP;
    assign cin_iso   = lp_active ? cin_q : 1'b0;

    wire is_adder_op = (op_iso == `OP_ADD) || (op_iso == `OP_SUB) ||
                       (op_iso == `OP_ADC) || (op_iso == `OP_SBC) ||
                       (op_iso == `OP_INC) || (op_iso == `OP_DEC) ||
                       (op_iso == `OP_NEG) || (op_iso == `OP_CMP);
    wire is_shift_op = (op_iso == `OP_SLL) || (op_iso == `OP_SRL) ||
                       (op_iso == `OP_SRA) || (op_iso == `OP_ROL) ||
                       (op_iso == `OP_ROR);
    wire is_mul_op   = (op_iso == `OP_MUL) || (op_iso == `OP_MULS);
    wire is_mul_sgn  = (op_iso == `OP_MULS);

    // Adder operand preparation
    reg [WIDTH-1:0] add_op_a;
    reg [WIDTH-1:0] add_op_b;
    reg             add_op_cin;

    always @(*) begin
        add_op_a   = {WIDTH{1'b0}};
        add_op_b   = {WIDTH{1'b0}};
        add_op_cin = 1'b0;

        if ((LOW_POWER == 0) || is_adder_op) begin
            case (op_iso)
                `OP_ADD: begin
                    add_op_a   = a_iso;
                    add_op_b   = b_iso;
                    add_op_cin = 1'b0;
                end
                `OP_ADC: begin
                    add_op_a   = a_iso;
                    add_op_b   = b_iso;
                    add_op_cin = cin_iso;
                end
                `OP_SUB,
                `OP_CMP: begin
                    add_op_a   = a_iso;
                    add_op_b   = ~b_iso;
                    add_op_cin = 1'b1;
                end
                `OP_SBC: begin
                    add_op_a   = a_iso;
                    add_op_b   = ~b_iso;
                    add_op_cin = cin_iso;
                end
                `OP_INC: begin
                    add_op_a   = a_iso;
                    add_op_b   = {WIDTH{1'b0}};
                    add_op_cin = 1'b1;
                end
                `OP_DEC: begin
                    add_op_a   = a_iso;
                    add_op_b   = ~ONE_VAL;
                    add_op_cin = 1'b1;
                end
                `OP_NEG: begin
                    add_op_a   = {WIDTH{1'b0}};
                    add_op_b   = ~a_iso;
                    add_op_cin = 1'b1;
                end
                default: begin
                    add_op_a   = {WIDTH{1'b0}};
                    add_op_b   = {WIDTH{1'b0}};
                    add_op_cin = 1'b0;
                end
            endcase
        end
    end

    // Isolated operands for shifter and multiplier
    wire [WIDTH-1:0] sh_a_in    = ((LOW_POWER != 0) && !is_shift_op) ? {WIDTH{1'b0}} : a_iso;
    wire [WIDTH-1:0] sh_b_in    = ((LOW_POWER != 0) && !is_shift_op) ? {WIDTH{1'b0}} : b_iso;
    wire [4:0]       sh_op_in   = ((LOW_POWER != 0) && !is_shift_op) ? `OP_SLL       : op_iso;

    wire [WIDTH-1:0] mul_a_in   = ((LOW_POWER != 0) && !is_mul_op) ? {WIDTH{1'b0}} : a_iso;
    wire [WIDTH-1:0] mul_b_in   = ((LOW_POWER != 0) && !is_mul_op) ? {WIDTH{1'b0}} : b_iso;
    wire             mul_sgn_in = ((LOW_POWER != 0) && !is_mul_op) ? 1'b0          : is_mul_sgn;

    // -------------------------------------------------------------------------
    // Shared Shifter, Multiplier Front-End & Logic Unit (Stage 1)
    // -------------------------------------------------------------------------
    wire [WIDTH-1:0]   sh_y;
    wire               sh_carry;
    wire [2*WIDTH-1:0] mul_sum_vec;
    wire [2*WIDTH-1:0] mul_carry_vec;
    wire [2*WIDTH-1:0] mul_prod_comb;

    alu_barrel_shifter #(.WIDTH(WIDTH)) u_shifter (
        .a           (sh_a_in),
        .b           (sh_b_in),
        .opcode      (sh_op_in),
        .y           (sh_y),
        .shift_carry (sh_carry)
    );

    mul_unit #(
        .WIDTH    (WIDTH),
        .MUL_ARCH (MUL_ARCH)
    ) u_mul (
        .a         (mul_a_in),
        .b         (mul_b_in),
        .is_signed (mul_sgn_in),
        .sum_vec   (mul_sum_vec),
        .carry_vec (mul_carry_vec),
        .prod      (mul_prod_comb)
    );

    reg [WIDTH-1:0] logic_y;
    always @(*) begin
        case (op_iso)
            `OP_AND:   logic_y = a_iso & b_iso;
            `OP_OR:    logic_y = a_iso | b_iso;
            `OP_XOR:   logic_y = a_iso ^ b_iso;
            `OP_NOT:   logic_y = ~a_iso;
            `OP_NAND:  logic_y = ~(a_iso & b_iso);
            `OP_NOR:   logic_y = ~(a_iso | b_iso);
            `OP_XNOR:  logic_y = ~(a_iso ^ b_iso);
            `OP_PASSB: logic_y = b_iso;
            `OP_MINU:  logic_y = (a_iso < b_iso) ? a_iso : b_iso;
            `OP_MAXU:  logic_y = (a_iso > b_iso) ? a_iso : b_iso;
            `OP_MINS:  logic_y = ($signed(a_iso) < $signed(b_iso)) ? a_iso : b_iso;
            `OP_MAXS:  logic_y = ($signed(a_iso) > $signed(b_iso)) ? a_iso : b_iso;
            default:   logic_y = {WIDTH{1'b0}};
        endcase
    end

    // -------------------------------------------------------------------------
    // Execution Datapath: PIPELINE=0 (1-stage) vs PIPELINE=1 (2-stage)
    // -------------------------------------------------------------------------
    wire [WIDTH-1:0] next_result;
    wire [WIDTH-1:0] next_result_hi;
    wire [4:0]       next_flags;

    generate
        if (PIPELINE == 0) begin : gen_pipe0
            /* verilator lint_off UNUSEDSIGNAL */
            wire [2*WIDTH-1:0] _unused_svec = mul_sum_vec;
            wire [2*WIDTH-1:0] _unused_cvec = mul_carry_vec;
            /* verilator lint_on UNUSEDSIGNAL */

            wire [WIDTH-1:0] add_sum;
            wire             add_cout;
            wire             add_ovf;

            adder_unit #(
                .WIDTH      (WIDTH),
                .ADDER_ARCH (ADDER_ARCH)
            ) u_adder (
                .a    (add_op_a),
                .b    (add_op_b),
                .cin  (add_op_cin),
                .sum  (add_sum),
                .cout (add_cout)
            );

            assign add_ovf = (add_op_a[WIDTH-1] == add_op_b[WIDTH-1]) &&
                             (add_sum[WIDTH-1]  != add_op_a[WIDTH-1]);

            alu_result_mux #(
                .WIDTH   (WIDTH),
                .HAS_MUL (HAS_MUL)
            ) u_mux (
                .opcode    (op_iso),
                .add_sum   (add_sum),
                .add_cout  (add_cout),
                .add_ovf   (add_ovf),
                .sh_y      (sh_y),
                .sh_carry  (sh_carry),
                .logic_y   (logic_y),
                .mul_prod  (mul_prod_comb),
                .result    (next_result),
                .result_hi (next_result_hi),
                .flags     (next_flags)
            );

            assign valid_stage_out = valid_s1;
        end else begin : gen_pipe1
            /* verilator lint_off UNUSEDSIGNAL */
            wire [2*WIDTH-1:0] _unused_pcomb = mul_prod_comb;
            /* verilator lint_on UNUSEDSIGNAL */

            wire [HALF-1:0] add_lo_sum;
            wire            add_lo_cout;

            adder_unit #(
                .WIDTH      (HALF),
                .ADDER_ARCH (ADDER_ARCH)
            ) u_adder_lo (
                .a    (add_op_a[HALF-1:0]),
                .b    (add_op_b[HALF-1:0]),
                .cin  (add_op_cin),
                .sum  (add_lo_sum),
                .cout (add_lo_cout)
            );

            wire gclk_pipe;
            if (LOW_POWER != 0) begin : gen_lp_pipe
                alu_icg u_icg_pipe (
                    .clk  (clk),
                    .en   (valid_s1 | (~rst_n)),
                    .te   (test_mode),
                    .gclk (gclk_pipe)
                );
            end else begin : gen_nolp_pipe
                assign gclk_pipe = clk;
            end

            reg [4:0]         op_s2;
            reg [HALF-1:0]    add_lo_sum_q;
            reg               add_lo_cout_q;
            reg [HALF-1:0]    add_hi_a_q;
            reg [HALF-1:0]    add_hi_b_q;
            reg [WIDTH-1:0]   sh_y_q;
            reg               sh_carry_q;
            reg [WIDTH-1:0]   logic_y_q;
            reg [2*WIDTH-1:0] mul_sum_q;
            reg [2*WIDTH-1:0] mul_carry_q;
            reg               valid_s2;

            always @(posedge gclk_pipe) begin
                if (!rst_n) begin
                    op_s2         <= `OP_NOP;
                    add_lo_sum_q  <= {HALF{1'b0}};
                    add_lo_cout_q <= 1'b0;
                    add_hi_a_q    <= {HALF{1'b0}};
                    add_hi_b_q    <= {HALF{1'b0}};
                    sh_y_q        <= {WIDTH{1'b0}};
                    sh_carry_q    <= 1'b0;
                    logic_y_q     <= {WIDTH{1'b0}};
                    mul_sum_q     <= {2*WIDTH{1'b0}};
                    mul_carry_q   <= {2*WIDTH{1'b0}};
                end else if (valid_s1) begin
                    op_s2         <= op_iso;
                    add_lo_sum_q  <= add_lo_sum;
                    add_lo_cout_q <= add_lo_cout;
                    add_hi_a_q    <= add_op_a[WIDTH-1:HALF];
                    add_hi_b_q    <= add_op_b[WIDTH-1:HALF];
                    sh_y_q        <= sh_y;
                    sh_carry_q    <= sh_carry;
                    logic_y_q     <= logic_y;
                    mul_sum_q     <= mul_sum_vec;
                    mul_carry_q   <= mul_carry_vec;
                end
            end

            always @(posedge clk) begin
                if (!rst_n)
                    valid_s2 <= 1'b0;
                else
                    valid_s2 <= valid_s1;
            end

            // Stage 2: High-half adder + final multiplier CPA + result/flag mux
            wire [HALF-1:0]    add_hi_sum;
            wire               add_cout_s2;
            wire [WIDTH-1:0]   add_sum_s2;
            wire               add_ovf_s2;
            wire [2*WIDTH-1:0] mul_prod_s2;

            adder_unit #(
                .WIDTH      (HALF),
                .ADDER_ARCH (ADDER_ARCH)
            ) u_adder_hi (
                .a    (add_hi_a_q),
                .b    (add_hi_b_q),
                .cin  (add_lo_cout_q),
                .sum  (add_hi_sum),
                .cout (add_cout_s2)
            );

            assign add_sum_s2  = {add_hi_sum, add_lo_sum_q};
            assign add_ovf_s2  = (add_hi_a_q[HALF-1] == add_hi_b_q[HALF-1]) &&
                                 (add_hi_sum[HALF-1] != add_hi_a_q[HALF-1]);
            assign mul_prod_s2 = (HAS_MUL == 0) ? {2*WIDTH{1'b0}} : (mul_sum_q + mul_carry_q);

            alu_result_mux #(
                .WIDTH   (WIDTH),
                .HAS_MUL (HAS_MUL)
            ) u_mux (
                .opcode    (op_s2),
                .add_sum   (add_sum_s2),
                .add_cout  (add_cout_s2),
                .add_ovf   (add_ovf_s2),
                .sh_y      (sh_y_q),
                .sh_carry  (sh_carry_q),
                .logic_y   (logic_y_q),
                .mul_prod  (mul_prod_s2),
                .result    (next_result),
                .result_hi (next_result_hi),
                .flags     (next_flags)
            );

            assign valid_stage_out = valid_s2;
        end
    endgenerate

    // -------------------------------------------------------------------------
    // Output Registers
    // -------------------------------------------------------------------------
    always @(posedge gclk_out) begin
        if (!rst_n) begin
            result    <= {WIDTH{1'b0}};
            result_hi <= {WIDTH{1'b0}};
            flags     <= 5'd0;
        end else if (valid_stage_out) begin
            result    <= next_result;
            result_hi <= next_result_hi;
            flags     <= next_flags;
        end
    end

    always @(posedge clk) begin
        if (!rst_n)
            valid_out <= 1'b0;
        else
            valid_out <= valid_stage_out;
    end
endmodule
