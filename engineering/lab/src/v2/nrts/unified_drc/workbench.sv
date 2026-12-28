`timescale 1ns/1ns
// Behavioral interface fixtures. No processor timing, motor mechanics, modulator, or sensor noise model.
module workbench;
  bit wake, step, direction, enable_n, sck, dout, sample_strobe;
  integer trace, idx, domain;
  integer serial_count, bit_idx;
  reg [23:0] sensor_word, reader_word;
  bit serial_active;
  task automatic log_edge(input string name, input bit level);
    $fdisplay(trace, "%0d %0d %0d %s %0d", domain,idx,$time,name,level);
  endtask
  always @(wake)      if(domain==1) log_edge("WAKE",wake);
  always @(step)      if(domain==1) log_edge("STEP",step);
  always @(direction) if(domain==1) log_edge("DIR",direction);
  always @(enable_n)  if(domain==1) log_edge("nEN",enable_n);
  always @(sck)       if(domain==2) log_edge("SCK",sck);
  always @(dout)      if(domain==2) log_edge("DOUT",dout);
  always @(sample_strobe) if(domain==2 && sample_strobe) log_edge("SAMPLE",dout);
  // Data becomes valid 95 ns after a rising edge in this behavioral transmitter.
  always @(posedge sck) begin
    if(serial_active) begin
      if (serial_count < 24) dout <= #95 sensor_word[23-serial_count];
      else dout <= #95 1'b1;
      serial_count = serial_count + 1;
    end
  end
  task automatic digital(input integer i, input integer h, input integer l, input integer setup_ns,
                     input integer hold_ns, input integer enable_ns, input integer wake_ns);
    integer lead;
    begin
      domain=0; #10; step=0; direction=0; enable_n=1; wake=0; #10;
      idx=i; domain=1; lead=3000000;
      $fdisplay(trace,"1 %0d %0d BEGIN 0",idx,$time);
      fork
        begin #(lead-wake_ns) wake=1; end
        begin #(lead-enable_ns) enable_n=0; end
        begin #(lead-setup_ns) direction=1; #(setup_ns+hold_ns) direction=0; end
        begin #(lead) step=1; #(h) step=0; #(l) step=1; #(h) step=0; end
      join
      #5000;
      $fdisplay(trace,"1 %0d %0d END 0",idx,$time);
      domain=0;
    end
  endtask
  task automatic conversion(input integer i, input [23:0] word_in, input integer clocks,
             input integer h, input integer l, input integer wait_ns, input integer sample_ns);
    integer j;
    begin
      domain=0; #10; sample_strobe=0; sck=0; dout=1; reader_word=0; serial_count=0;
      sensor_word=word_in; serial_active=1; idx=i; #20; domain=2;
      $fdisplay(trace,"2 %0d %0d BEGIN 0",idx,$time);
      #10; dout=0;
      #(wait_ns);
      for(j=0;j<clocks;j=j+1) begin
        sck=1;
        if(j<24) begin
          #(sample_ns);
          sample_strobe=1;
          reader_word={reader_word[22:0],dout};
          #1; sample_strobe=0; #(h-sample_ns-1);
        end else #(h);
        sck=0;
        #(l);
      end
      $fdisplay(trace,"2 %0d %0d WORD %0d",idx,$time,$signed(reader_word));
      $fdisplay(trace,"2 %0d %0d COUNT %0d",idx,$time,serial_count);
      serial_active=0;domain=0;
    end
  endtask
  initial begin
    trace=$fopen("edges.txt","w");
    if(!trace) $fatal(1,"cannot create edge log");
    domain=0; idx=0; serial_active=0;
    `include "vectors.svh"
    $fclose(trace);
    $display("NRTS_FINISHED");
    $finish;
  end
endmodule
