// One projected word of one CTA. A reset selects a block and consumer for this run.
module exchange (
    input wire clk, reset,
    input wire [5:0] select_block,
    input wire [7:0] select_thread,
    input wire [4:0] tag,
    input wire [255:0] arrivals,
    output reg [5:0] b,
    output reg [7:0] t,
    output wire [4:0] gen,
    output wire [255:0] pending,
    output wire [7:0] seen,
    output reg [31:0] slot,
    output reg [3:0] retired,
    output wire commit,
    output wire [31:0] index, data
);
    wire [255:0] fresh;
    wire [7:0] warps;
    wire fire;
    lane_barrier lanes (clk, reset, tag, arrivals, gen, pending, fresh,
                        seen, warps, fire);
    wire [7:0] producer = t + 8'd33;
    wire write_slot = !gen[0] && fresh[producer];
    assign commit = gen[0] && fresh[t];
    assign index = {15'b0, gen[3:1], b, t};
    assign data = slot;

    always @(posedge clk) begin
        if (reset) begin
            b <= select_block;
            t <= select_thread;
            retired <= 0;
        end else begin
            if (write_slot) slot <= {15'b0, gen[3:1], b, producer};
            if (commit) retired <= retired + 4'd1;
        end
    end
endmodule
