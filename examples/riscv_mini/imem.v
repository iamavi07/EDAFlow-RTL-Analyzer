// 256-word instruction ROM with a tiny test program.
module imem (
    input      [7:0]  addr,
    output reg [31:0] instr
);
    always @(*) begin
        case (addr)
            8'd0:    instr = 32'h00500093; // addi x1, x0, 5
            8'd1:    instr = 32'h00300113; // addi x2, x0, 3
            8'd2:    instr = 32'h002081b3; // add  x3, x1, x2
            8'd3:    instr = 32'h40208233; // sub  x4, x1, x2
            8'd4:    instr = 32'h0020f2b3; // and  x5, x1, x2
            8'd5:    instr = 32'h00302023; // sw   x3, 0(x0)
            8'd6:    instr = 32'h00002303; // lw   x6, 0(x0)
            8'd7:    instr = 32'h00630463; // beq  x6, x6, +8
            8'd8:    instr = 32'h00000013; // nop
            8'd9:    instr = 32'hff5ff06f; // jal  x0, -12
            default: instr = 32'h00000013; // nop
        endcase
    end
endmodule
