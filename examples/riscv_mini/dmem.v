// 256-word data memory.
module dmem (
    input         clk,
    input         we,
    input  [7:0]  addr,
    input  [31:0] wdata,
    output [31:0] rdata
);
    reg [31:0] mem [255:0];

    always @(posedge clk) begin
        if (we)
            mem[addr] <= wdata;
    end

    assign rdata = mem[addr];
endmodule
