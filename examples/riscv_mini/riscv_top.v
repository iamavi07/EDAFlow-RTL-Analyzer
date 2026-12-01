// riscv_mini: a small single-cycle RV32I subset (ADD/SUB/AND/OR/XOR/SLT, ADDI/ANDI/ORI/XORI,
// LW/SW, BEQ, JAL, LUI). It exists to give EDAFlow a realistic multi-module hierarchy:
//
//   riscv_top
//   ├── u_pc      : pc_reg
//   ├── u_imem    : imem
//   ├── u_control : control_unit
//   ├── u_regfile : regfile
//   ├── u_immgen  : imm_gen
//   ├── u_alu     : alu
//   └── u_dmem    : dmem
//
// Clean design: EDAFlow should report no connectivity errors.

module riscv_top (
    input         clk,
    input         rst_n,
    output [31:0] pc_out,
    output [31:0] alu_result_out
);
    wire [31:0] pc, pc_next, pc_plus4, pc_target;
    wire [31:0] instr;
    wire [31:0] rs1_data, rs2_data, imm, alu_b, alu_result, mem_rdata, wb_data;
    wire        reg_write, alu_src, mem_write, mem_to_reg, branch, jump, alu_zero;
    wire [3:0]  alu_op;
    wire        take_branch;

    assign pc_plus4    = pc + 32'd4;
    assign take_branch = (branch & alu_zero) | jump;
    assign pc_target   = pc + imm;
    assign pc_next     = take_branch ? pc_target : pc_plus4;
    assign pc_out      = pc;
    assign alu_result_out = alu_result;

    pc_reg u_pc (
        .clk    (clk),
        .rst_n  (rst_n),
        .pc_next(pc_next),
        .pc     (pc)
    );

    imem u_imem (
        .addr (pc[9:2]),
        .instr(instr)
    );

    control_unit u_control (
        .opcode    (instr[6:0]),
        .funct3    (instr[14:12]),
        .funct7_5  (instr[30]),
        .reg_write (reg_write),
        .alu_src   (alu_src),
        .mem_write (mem_write),
        .mem_to_reg(mem_to_reg),
        .branch    (branch),
        .jump      (jump),
        .alu_op    (alu_op)
    );

    regfile u_regfile (
        .clk      (clk),
        .we       (reg_write),
        .rs1_addr (instr[19:15]),
        .rs2_addr (instr[24:20]),
        .rd_addr  (instr[11:7]),
        .rd_data  (wb_data),
        .rs1_data (rs1_data),
        .rs2_data (rs2_data)
    );

    imm_gen u_immgen (
        .instr(instr),
        .imm  (imm)
    );

    assign alu_b = alu_src ? imm : rs2_data;

    alu u_alu (
        .a      (rs1_data),
        .b      (alu_b),
        .alu_op (alu_op),
        .result (alu_result),
        .zero   (alu_zero)
    );

    dmem u_dmem (
        .clk  (clk),
        .we   (mem_write),
        .addr (alu_result[9:2]),
        .wdata(rs2_data),
        .rdata(mem_rdata)
    );

    assign wb_data = jump ? pc_plus4 : (mem_to_reg ? mem_rdata : alu_result);
endmodule
