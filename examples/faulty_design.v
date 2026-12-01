// Intentionally faulty design. Each defect is labelled with the check that must report it.
// Expected: 1 error, 5 warnings, 1 info (see docs/verification.md).

module and_gate (input a, input b, output y);
    assign y = a & b;
endmodule

module or_gate (input a, input b, output y);
    assign y = a | b;
endmodule

module top (
    input  clk,
    input  a,
    input  b,
    input  c,
    output y,
    output z,
    output q
);

wire temp;            // B. UNDRIVEN_NET  : read by 'assign y = temp' but nothing drives it
wire shared;          // C. MULTIPLE_DRIVERS : two assigns below
wire unused_signal;   // D. UNUSED_SIGNAL : declared, never driven, never read
wire t1;

and_gate U1 (         // A. UNCONNECTED_PORT : input b explicitly left open
    .a(a),
    .b(),
    .y(t1)
);

or_gate U2 (          // A. UNCONNECTED_PORT : input b omitted entirely
    .a(t1),
    .y(z)
);

assign y = temp;

assign shared = a;
assign shared = b;    // second driver of 'shared'

reg q_r;
always @(posedge clk)
    q_r <= shared ^ c;
assign q = q_r;

missing_cell U3 (     // info UNDEFINED_MODULE : module not provided
    .i(c)
);

endmodule
