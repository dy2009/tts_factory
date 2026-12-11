import os
import sys
import torch



def print_model_bin_layer_info(g_model_path):
    g_state_dict = torch.load(g_model_path, map_location="cpu")

    dst_f = open("vocos_model_info.txt","w",encoding="utf8")

    print("g_state_dict ---------------------------------------- ")
    for param_tensor in g_state_dict:
        print(param_tensor, "\t", g_state_dict[param_tensor].size())
        #
        out_line = param_tensor + "=" + str(g_state_dict[param_tensor].size())
        #
        dst_f.write(out_line + "\n")
    print("g_state_dict ----------------------------------------end ")
    dst_f.close()
    return 


def write_big_model_to_bin(in_model_file,out_model_file):

    g_big_model = torch.load(in_model_file, map_location="cpu")
    g_state_dict = g_big_model["state_dict"]

    out_dict = {}


    for param_tensor in g_state_dict:

        seg_list = param_tensor.split(".")
        net_name = seg_list[0]

        if(net_name in ["feature_extractor","backbone","head"]):
            #print(param_tensor)
            out_dict[param_tensor] = g_state_dict[param_tensor]
    #
    torch.save(out_dict,out_model_file)

    return 




if __name__ == "__main__":
    in_model_file = sys.argv[1]
    out_model_file = sys.argv[2]
    #
    write_big_model_to_bin(in_model_file,out_model_file)
