// The reference release condition is a single flat 256-thread set comparison.
// The eight-warp structure is checked independently as a representation invariant.
module lane_contract (
    input  wire         clk, reset,
    input  wire [4:0]   tag,
    input  wire [255:0] arrivals,
    output wire [4:0]   generation,
    output wire [255:0] pending, accepted,
    output wire [7:0]   seen, accepted_warps,
    output wire         fire, ok
);
    lane_barrier dut (clk, reset, tag, arrivals, generation, pending, accepted,
                      seen, accepted_warps, fire);

    wire match = generation < 16 && generation == tag;
    wire [255:0] next_set = match ? pending | arrivals : pending;
    wire [255:0] fresh = reset ? 256'b0 : next_set ^ pending;
    wire complete = !reset && next_set == {256{1'b1}};
    wire [7:0] old_full, next_full;
    genvar w;
    generate
        for (w=0; w<8; w=w+1) begin: spec
            assign old_full[w]  = pending[32*w+31 : 32*w] == 32'hffffffff;
            assign next_full[w] = next_set[32*w+31 : 32*w] == 32'hffffffff;
        end
    endgenerate
    wire legal = seen == old_full && (generation < 16 ? !(&pending)
                                    : generation == 16 && pending == 0);
    reg check_edge, io_good;
    reg [255:0] expected;
    reg [4:0] epoch;
    always @(posedge clk) begin
        check_edge <= reset || legal;
        io_good <= fire == complete && accepted == fresh &&
                   accepted_warps == (reset ? 8'b0 : next_full ^ old_full);
        expected <= reset || complete ? 256'b0 : next_set;
        epoch <= reset ? 0 : generation + complete;
    end
    assign ok = !check_edge || (io_good && legal && pending == expected &&
                                generation == epoch);
endmodule
