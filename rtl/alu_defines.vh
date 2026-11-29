`ifndef ALU_DEFINES_VH
`define ALU_DEFINES_VH

// Adder architecture encodings (ADDER_ARCH)
`define ADDER_RIPPLE      0
`define ADDER_CLA         1
`define ADDER_CSEL        2
`define ADDER_KOGGE_STONE 3
`define ADDER_BRENT_KUNG  4

// Multiplier architecture encodings (MUL_ARCH)
`define MUL_NONE    0
`define MUL_ARRAY   1
`define MUL_WALLACE 2
`define MUL_BOOTH   3

// 5-bit ALU Opcode Table
`define OP_NOP   5'h00
`define OP_ADD   5'h01
`define OP_SUB   5'h02
`define OP_ADC   5'h03
`define OP_SBC   5'h04
`define OP_INC   5'h05
`define OP_DEC   5'h06
`define OP_NEG   5'h07
`define OP_AND   5'h08
`define OP_OR    5'h09
`define OP_XOR   5'h0A
`define OP_NOT   5'h0B
`define OP_NAND  5'h0C
`define OP_NOR   5'h0D
`define OP_XNOR  5'h0E
`define OP_PASSB 5'h0F
`define OP_SLL   5'h10
`define OP_SRL   5'h11
`define OP_SRA   5'h12
`define OP_ROL   5'h13
`define OP_ROR   5'h14
`define OP_CMP   5'h15
`define OP_MINU  5'h16
`define OP_MAXU  5'h17
`define OP_MINS  5'h18
`define OP_MAXS  5'h19
`define OP_MUL   5'h1A
`define OP_MULS  5'h1B

// Flag bit positions inside flags[4:0]
`define FLAG_Z 0
`define FLAG_N 1
`define FLAG_C 2
`define FLAG_V 3
`define FLAG_P 4

`endif
