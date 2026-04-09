Use tree_view.bin to represent hex TLS messsage values in clear form

``` bash
Example:
./tree_view.bin 0x16030b00053a00f87025cedd5000001403bf0000                                        
--{0:MainType}**                                  MainType                                
  |--{0:TLSRecord}                                TLSRecord:handshake                     
  |  |--[0:type]                                  Type:handshake                          | 16                      | handshake (22)
  |  |--[1:version]                               ProtocolVersion:unknown                 | 03 0B                   | unknown (779)
  |  |--[2:length]                                IntegerField                            | 00 05                   | 5
  |   --<UF>{3:hsMsg}                             HandshakeMessage                        
  |     |--[0:type]                               HandshakeType:unknown                   | 3A                      | unknown (58)
  |     |--[1:length]                             IntegerField                            | 00 F8 70                | 63600
  |      >>[2:unknown]                            OpaqueField                             | 25                      | 
  |--{1:TLSRecord}                                TLSRecord:unknown                       
  |  |--[0:type]                                  Type:unknown                            | CE                      | unknown (206)
  |  |--[1:version]                               ProtocolVersion:unknown                 | DD 50                   | unknown (56656)
  |  |--[2:length]                                IntegerField                            | 00 00                   | 0
  |   --[3:unknown]                               OpaqueField                             |                         | 
   --{2:TLSRecord}                                TLSRecord:change_cipher_spec            
     |--[0:type]                                  Type:change_cipher_spec                 | 14                      | change_cipher_spec (20)
     |--[1:version]                               ProtocolVersion:unknown                 | 03 BF                   | unknown (959)
     |--[2:length]                                IntegerField                            | 00 00                   | 0
      --[3:unknown]                               OpaqueField      
```