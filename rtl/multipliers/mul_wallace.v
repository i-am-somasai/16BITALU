`timescale 1ns/1ps
// Parameterized Baugh-Wooley Wallace 3:2 CSA Reduction Tree Multiplier
// Supports unsigned (is_signed=0) and signed (is_signed=1) across WIDTH = 8..32.
module mul_wallace #(
    parameter WIDTH = 16
) (
    input  wire [WIDTH-1:0]   a,
    input  wire [WIDTH-1:0]   b,
    input  wire               is_signed,
    output reg  [2*WIDTH-1:0] sum_vec,
    output reg  [2*WIDTH-1:0] carry_vec
);
    localparam integer W2       = 2 * WIDTH;
    localparam integer MAX_ROWS = WIDTH + 1;
    localparam integer STAGES   = (WIDTH <= 8) ? 5 : (WIDTH <= 16) ? 6 : 8;

    wire [W2-1:0] pp_row [0:WIDTH-1];
    wire [W2-1:0] corr_row;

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

        for (j = 0; j < W2; j = j + 1) begin : gen_corr
            if ((j == WIDTH) || (j == (W2 - 1))) begin : gen_corr_bit
                assign corr_row[j] = is_signed;
            end else begin : gen_corr_zero
                assign corr_row[j] = 1'b0;
            end
        end
    endgenerate

    reg [W2-1:0] rows_cur [0:MAX_ROWS-1];
    reg [W2-1:0] rows_nxt [0:MAX_ROWS-1];
    reg [W2-2:0] maj_tmp;
    integer st, idx, groups, rem, cur_cnt, nxt_cnt;

    always @(*) begin
        for (idx = 0; idx < WIDTH; idx = idx + 1) begin
            rows_cur[idx] = pp_row[idx];
        end
        rows_cur[WIDTH] = corr_row;
        cur_cnt   = MAX_ROWS;
        nxt_cnt   = MAX_ROWS;
        groups    = 0;
        rem       = 0;
        maj_tmp   = {(W2-1){1'b0}};
        sum_vec   = {W2{1'b0}};
        carry_vec = {W2{1'b0}};

        for (st = 0; st < STAGES; st = st + 1) begin
            for (idx = 0; idx < MAX_ROWS; idx = idx + 1) begin
                rows_nxt[idx] = {W2{1'b0}};
            end
            if (cur_cnt > 2) begin
                groups  = cur_cnt / 3;
                rem     = cur_cnt % 3;
                nxt_cnt = groups * 2 + rem;
                for (idx = 0; idx < MAX_ROWS; idx = idx + 1) begin
                    if (idx < groups) begin
                        rows_nxt[2*idx] = rows_cur[3*idx] ^ rows_cur[3*idx+1] ^ rows_cur[3*idx+2];
                        maj_tmp = (rows_cur[3*idx][W2-2:0]   & rows_cur[3*idx+1][W2-2:0]) |
                                  (rows_cur[3*idx+1][W2-2:0] & rows_cur[3*idx+2][W2-2:0]) |
                                  (rows_cur[3*idx][W2-2:0]   & rows_cur[3*idx+2][W2-2:0]);
                        rows_nxt[2*idx+1] = {maj_tmp, 1'b0};
                    end
                end
                if (rem >= 1) begin
                    rows_nxt[2*groups] = rows_cur[3*groups];
                end
                if (rem == 2) begin
                    rows_nxt[2*groups+1] = rows_cur[3*groups+1];
                end
                for (idx = 0; idx < MAX_ROWS; idx = idx + 1) begin
                    rows_cur[idx] = rows_nxt[idx];
                end
                cur_cnt = nxt_cnt;
            end
        end

        sum_vec   = rows_cur[0];
        carry_vec = rows_cur[1];
    end
endmodule
