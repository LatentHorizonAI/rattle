// Original single-CTA collector. One bit per thread, one generation per batch.
// Lane i of warp w occupies bit 32*w+i. The warp board suppresses repeat reports.
module lane_barrier (
    input  wire         clk, reset,
    input  wire [4:0]   tag,
    input  wire [255:0] arrivals,
    output wire [4:0]   generation,
    output reg  [255:0] pending,
    output wire [255:0] accepted,
    output wire [7:0]   seen, accepted_warps,
    output wire         fire
);
    wire eligible = !reset && generation < 5'd16 && tag == generation;
    assign accepted = eligible ? (arrivals & ~pending) : 256'b0;
    wire [255:0] merged = pending | accepted;
    wire [7:0] full;
    genvar w;
    generate
        for (w=0; w<8; w=w+1) begin: detect
            assign full[w] = &merged[32*w +: 32];
        end
    endgenerate

    cta_barrier board (clk, reset, tag, full, generation, seen, accepted_warps, fire);

    always @(posedge clk) begin
        if (reset || fire) pending <= 256'b0;
        else pending <= merged;
    end
endmodule
