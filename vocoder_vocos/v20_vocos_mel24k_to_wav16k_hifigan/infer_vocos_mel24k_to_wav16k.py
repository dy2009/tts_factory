import os
import sys
import numpy as np
import torch
from vocos import Vocos_v2
import soundfile as sf
from vocos.feature_extractors import MelSpectrogramFeatures

import librosa



if __name__ == "__main__":

    in_mel100_dir = sys.argv[1]
    out_wav16k_dir = sys.argv[2]

    vocos_m_dir = "/data_02/kdw_tts/vocos_mel24k_wav16k_portuguese/m_vocos"
    vocos_config_path = os.path.join(vocos_m_dir,"config.yaml")

    
    spk_name = ['lizy']

    device = torch.device("cuda")
    

    vocos = Vocos_v2.from_pretrained(vocos_m_dir,device).to(device)
    mel_transform = MelSpectrogramFeatures().to(device)

    in_mel_list = os.listdir(in_mel100_dir)
    in_mel_list.sort()

    for i in range(len(in_mel_list)):

        cur_i_mel = in_mel_list[i]
        if(cur_i_mel[-4:] != ".npy"):
            continue
        #
        cur_i_mel_name = cur_i_mel.split(".")[0]
        #
        cur_i_mel_path = os.path.join(in_mel100_dir,cur_i_mel)

        mel_tensor = torch.from_numpy(np.load(cur_i_mel_path)).unsqueeze(0).to(device)

        vocos_output = vocos.decode(mel_tensor, bandwidth_id=torch.tensor([1], device=device))
        audio = vocos_output.squeeze(0).detach().cpu().numpy()

        target_gain = -3
        current_gain = np.mean(np.abs(audio))

        # 计算需要应用的增益差值
        gain_difference = target_gain - current_gain

        audio = librosa.util.normalize(audio)*0.8


        write_path = os.path.join(out_wav16k_dir, cur_i_mel_name + '.wav')

        sf.write(write_path, audio, 16000, "PCM_16")
