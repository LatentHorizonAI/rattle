// Original single-CTA reference circuit. A bit is a full-warp completion event.
// One common tag per batch. A high fire is sampled at the advancing clock edge.
module cta_barrier (
    input  wire       clk,
    input  wire       reset,
    input  wire [4:0] tag,
    input  wire [7:0] arrivals,
    output reg  [4:0] generation,
    output reg  [7:0] seen,
    output wire [7:0] accepted,
    output wire       fire
);
    wire eligible = !reset && generation < 5'd16 && tag == generation;
    assign accepted = eligible ? (arrivals & ~seen) : 8'd0;
    wire [7:0] merged = seen | accepted;
    assign fire = eligible && (&merged);

    always @(posedge clk) begin
        if (reset) begin
            generation <= 5'd0;
            seen <= 8'd0;
        end else if (fire) begin
            generation <= generation + 5'd1;
            seen <= 8'd0;
        end else begin
            seen <= merged;
        end
    end
endmodule
