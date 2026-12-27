module exchange_contract (
    input wire clk, reset,
    input wire [5:0] select_block,
    input wire [7:0] select_thread,
    input wire [4:0] tag,
    input wire [255:0] arrivals,
    output wire [5:0] b,
    output wire [7:0] t,
    output wire [4:0] gen,
    output wire [3:0] retired,
    output wire commit, ok
);
    wire [255:0] pending;
    wire [7:0] seen;
    wire [31:0] slot, index, data;
    exchange dut (clk,reset,select_block,select_thread,tag,arrivals,
                  b,t,gen,pending,seen,slot,retired,commit,index,data);

    wire [7:0] full;
    genvar w;
    generate
        for (w=0; w<8; w=w+1) begin: spec
            assign full[w] = pending[32*w+31 : 32*w] == 32'hffffffff;
        end
    endgenerate
    wire legal = seen == full && (gen < 16 ? !(&pending)
                                     : gen == 16 && pending == 0);
    wire [7:0] p = t - 8'd223; // congruent to +33 modulo 256
    wire [31:0] base = ((gen >> 1) * 64 + b) * 256;
    wire valid_slot = gen < 16 && (gen[0] || pending[p]);
    wire consumed = gen[0] && pending[t];
    wire invariant = legal && (!valid_slot || slot == base + p) &&
                     retired == gen[4:1] + consumed;
    wire emit_now = !reset && gen < 16 && gen == tag && gen[0] &&
                    !pending[t] && arrivals[t];
    wire [31:0] out_base = (retired * 64 + b) * 256;
    reg check_edge, io_good;
    reg [5:0] expected_block;
    reg [7:0] expected_thread;
    reg [3:0] expected_count;
    always @(posedge clk) begin
        check_edge <= reset || invariant;
        io_good <= commit == emit_now && (!commit ||
                   (retired < 8 && index == out_base + t && data == out_base + p));
        expected_block <= reset ? select_block : b;
        expected_thread <= reset ? select_thread : t;
        expected_count <= reset ? 0 : retired + emit_now;
    end
    assign ok = !check_edge || (invariant && io_good && b == expected_block &&
                 t == expected_thread && retired == expected_count &&
                 (gen != 16 || retired == 8));
endmodule
