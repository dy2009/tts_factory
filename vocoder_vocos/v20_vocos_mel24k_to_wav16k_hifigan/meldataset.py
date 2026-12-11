import math
import os
import random
import torch
import torch.utils.data
import numpy as np
from librosa.util import normalize
from scipy.io.wavfile import read
import torchaudio


MAX_WAV_VALUE = 32768.0


# from speechbrain.pretrained import SpeakerRecognition
# g_model_dir = "/data_2/research/speechbrean/pretrained_models/spkrec-ecapa-voxceleb"
# g_spk_verifi = SpeakerRecognition.from_hparams(source=g_model_dir)



class Vocos_Dataset(torch.utils.data.Dataset):
    def __init__(self, train_list, split=True):
        
        self.train_list = train_list

        random.seed(1234)

        self.sample_rate = 16000
        self.piece_mel_frame_num = 128
        
        self.wav_hop_size = 192
        self.wav_win_size = (192 * 4)

        self.num_samples = self.wav_hop_size * self.piece_mel_frame_num
        self.split = split

        self.device = "cuda"


    def __getitem__(self, index):

        cur_item_dict = self.train_list[index]

        cur_id = cur_item_dict["id"]
        in_wav_path = cur_item_dict["wav"]
        in_mel_npy_path = cur_item_dict["mel"]

        # (100, 289)
        in_mel_tensor = torch.from_numpy(np.load(in_mel_npy_path))

        in_mel_frame_num = in_mel_tensor.size(-1)

        if(in_mel_frame_num < self.piece_mel_frame_num + 1):
            padding_size = self.piece_mel_frame_num + 1 - in_mel_tensor.size(1)
            in_mel_tensor = torch.nn.functional.pad(in_mel_tensor, (0, padding_size), mode='constant', value=0)


        y, y_sr = torchaudio.load(in_wav_path)
        # y = torch.squeeze(y)

        # print("y=",y.shape)

        # if y_sr != self.sampling_rate:
        #     y = torchaudio.functional.resample(y, orig_freq=y_sr, new_freq=self.sampling_rate)


        # spk_embedding_01 = g_spk_verifi.get_wav_embedding(in_wav_path).cpu()
        # spk_embedding_tensor = torch.squeeze(spk_embedding_01).detach()

        if y.size(-1) <= self.num_samples:
            pad_length = self.num_samples - y.size(-1)

            #y= torch.Size([1, 82673])
            padding_tensor = y.repeat(1, 1 + pad_length // y.size(-1))
            y = torch.cat((y, padding_tensor[:, :pad_length]), dim=1)
            #
            in_mel_tensor = in_mel_tensor[:,: self.piece_mel_frame_num + 1]

            
            assert in_mel_tensor.size(-1) == self.piece_mel_frame_num + 1
            #
            # print("wav=",y.shape,",in_mel_tensor=",in_mel_tensor.shape)
            
            return y, in_mel_tensor
        #


        if self.split:
            # start = np.random.randint(low=0, high=y.size(-1) - self.num_samples + 1)
            # y = y[:, start : start + self.num_samples]
            #

            #
            start_mel = np.random.randint(low=0, high=in_mel_frame_num - self.piece_mel_frame_num)

            #
            in_mel_tensor = in_mel_tensor[:,start_mel: start_mel + self.piece_mel_frame_num + 1]
            #
            start_wav = start_mel * self.wav_hop_size
            end_wav = (start_mel + self.piece_mel_frame_num) * self.wav_hop_size

            #
            y = y[:, start_wav : end_wav]

            # print("wav=",y.shape,",in_mel_tensor=",in_mel_tensor.shape)

            #
            return y, in_mel_tensor


    def __len__(self):
        return len(self.train_list)



def vocos_collate_fn(batch):
    y_list, mel_list = zip(*batch)
    
    mel_batch = torch.stack(mel_list, dim=0)
    
    max_len = max(y.shape[1] for y in y_list)
    
    y_batch = torch.zeros(len(y_list), 1, max_len)

    for i, y in enumerate(y_list):
        y_batch[i, :, :y.shape[1]] = y
    
    return y_batch, mel_batch
