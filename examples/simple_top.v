// The example from the project description: three inputs, one output, one internal wire,
// an AND gate feeding an OR gate. Expected result: no connectivity issues.

module and_gate (
    input  a,
    input  b,
    output y
);
    assign y = a & b;
endmodule

module or_gate (
    input  a,
    input  b,
    output y
);
    assign y = a | b;
endmodule

module top (
    input  a,
    input  b,
    input  c,
    output y
);

wire temp;

and_gate U1 (
    .a(a),
    .b(b),
    .y(temp)
);

or_gate U2 (
    .a(temp),
    .b(c),
    .y(y)
);

endmodule
