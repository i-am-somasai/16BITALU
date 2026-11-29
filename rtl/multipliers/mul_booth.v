`timescale 1ns/1ps
// Parameterized Radix-4 Booth Multiplier with 3:2 CSA Reduction Tree
// Supports unsigned (is_signed=0) and signed (is_signed=1) across even WIDTH = 8..32.
module mul_booth #(
    parameter WIDTH = 16
) (
    input  wire [WIDTH-1:0]   a,
    input  wire [WIDTH-1:0]   b,
    input  wire               is_signed,
    output reg  [2*WIDTH-1:0] sum_vec,
    output reg  [2*WIDTH-1:0] carry_vec
);
    localparam integer W2       = 2 * WIDTH;
    localparam integer W_EXT    = WIDTH + 2;
    localparam integer N_PP     = W_EXT / 2;
    localparam integer MAX_ROWS = N_PP + 1; // N_PP Booth rows + 1 packed hot-1 row
    localparam integer STAGES   = (WIDTH <= 8) ? 4 : (WIDTH <= 16) ? 5 : 6;

    wire [W2-1:0]    a_2w;
    wire [W2-1:0]    a_2w_x2;
    wire [W_EXT-1:0] b_ext;

    assign a_2w    = is_signed ? {{WIDTH{a[WIDTH-1]}}, a} : {{WIDTH{1'b0}}, a};
    assign a_2w_x2 = {a_2w[W2-2:0], 1'b0};
    assign b_ext   = is_signed ? {{2{b[WIDTH-1]}}, b} : {2'b00, b};

    reg [W2-1:0] pp_rows [0:N_PP-1];
    reg [W2-1:0] hot1_row;

    integer k;
    reg [2:0] trip;
    reg [W2-1:0] pp_unshifted;
    reg          hot1_bit;

    always @(*) begin
        hot1_row = {W2{1'b0}};
        for (k = 0; k < N_PP; k = k + 1) begin
            trip[2] = b_ext[2*k+1];
            trip[1] = b_ext[2*k];
            trip[0] = (k == 0) ? 1'b0 : b_ext[2*k-1];

            case (trip)
                3'b000,
                3'b111: begin
                    pp_unshifted = {W2{1'b0}};
                    hot1_bit     = 1'b0;
                end
                3'b001,
                3'b010: begin
                    pp_unshifted = a_2w;
                    hot1_bit     = 1'b0;
                end
                3'b011: begin
                    pp_unshifted = a_2w_x2;
                    hot1_bit     = 1'b0;
                end
                3'b100: begin
                    pp_unshifted = ~a_2w_x2;
                    hot1_bit     = 1'b1;
                end
                default: begin // 3'b101, 3'b110
                    pp_unshifted = ~a_2w;
                    hot1_bit     = 1'b1;
                end
            endcase

            pp_rows[k]    = pp_unshifted << (2 * k);
            hot1_row[2*k] = hot1_bit;
        end
    end

    // CSA reduction tree over MAX_ROWS
    reg [W2-1:0] rows_cur [0:MAX_ROWS-1];
    reg [W2-1:0] rows_nxt [0:MAX_ROWS-1];
    reg [W2-2:0] maj_tmp;
    integer st, idx, groups, rem, cur_cnt, nxt_cnt;

    always @(*) begin
        for (idx = 0; idx < N_PP; idx = idx + 1) begin
            rows_cur[idx] = pp_rows[idx];
        end
        rows_cur[N_PP] = hot1_row;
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
