// SAT miter. The old state is arbitrary, including for the reset case.
// Check the edge from SAT step 1 to 2, when the reference registers are valid.
module contract (
    input  wire       clk,
    input  wire       reset,
    input  wire [4:0] tag,
    input  wire [7:0] arrivals,
    output wire [4:0] generation,
    output wire [7:0] seen,
    output wire [7:0] accepted,
    output wire       fire,
    output wire       ok
);
    cta_barrier dut (clk, reset, tag, arrivals, generation, seen, accepted, fire);

    // 0..15 are active. 16 is quiescent. A full set never persists.
    wire legal = generation < 16 ? seen != 255 : generation == 16 && seen == 0;
    wire matching = tag == generation && generation < 16;
    wire [7:0] next_set;
    wire [7:0] fresh;
    genvar i;
    generate
        for (i=0; i<8; i=i+1) begin: bit_spec
            assign next_set[i] = seen[i] || (matching && arrivals[i]);
            assign fresh[i] = !reset && !seen[i] && next_set[i];
        end
    endgenerate

    function automatic [7:0] count(input [7:0] mask);
        integer j;
        begin
            count = 0;
            for (j=0; j<8; j=j+1) count = count + mask[j];
        end
    endfunction
    wire complete = !reset && count(next_set) == 8;
    wire [7:0] progress = {generation,3'b0} + count(seen);

    reg check_edge, io_good;
    reg [7:0] wanted_set, wanted_progress;
    reg [4:0] wanted_generation;
    always @(posedge clk) begin
        check_edge <= legal || reset;
        io_good <= accepted == fresh && fire == complete;
        wanted_set <= reset || complete ? 0 : next_set;
        wanted_generation <= reset ? 0 : generation + complete;
        wanted_progress <= reset ? 0 : progress + count(fresh);
    end
    assign ok = !check_edge || (io_good && legal && seen == wanted_set &&
                generation == wanted_generation && progress == wanted_progress);
endmodule
