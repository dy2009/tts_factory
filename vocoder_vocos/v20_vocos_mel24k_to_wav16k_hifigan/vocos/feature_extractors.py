from typing import List

import torch
import torchaudio
from encodec import EncodecModel
from torch import nn

from vocos.modules import safe_log


class FeatureExtractor(nn.Module):
    """Base class for feature extractors."""

    def forward(self, audio: torch.Tensor, **kwargs) -> torch.Tensor:
        """
        Extract features from the given audio.

        Args:
            audio (Tensor): Input audio waveform.

        Returns:
            Tensor: Extracted features of shape (B, C, L), where B is the batch size,
                    C denotes output features, and L is the sequence length.
        """
        raise NotImplementedError("Subclasses must implement the forward method.")


class MelSpectrogramFeatures_backup(FeatureExtractor):
    def __init__(self, sample_rate=24000, n_fft=1024, hop_length=256, n_mels=100, padding="center"):
        super().__init__()
        if padding not in ["center", "same"]:
            raise ValueError("Padding must be 'center' or 'same'.")
        self.padding = padding
        self.mel_spec = torchaudio.transforms.MelSpectrogram(
            sample_rate=sample_rate,
            n_fft=n_fft,
            hop_length=hop_length,
            n_mels=n_mels,
            center=padding == "center",
            power=1,
        )
        

    def forward(self, audio, **kwargs):
        
        print('MelSpectrogramFeatures================')
        
        if self.padding == "same":
            # print('same')
            # exit()
            pad = self.mel_spec.win_length - self.mel_spec.hop_length
            audio = torch.nn.functional.pad(audio, (pad // 2, pad // 2), mode="reflect")
        # print('not same')
        # exit()
        # y torch.Size([2, 54432])
        print('y', audio.shape)
        exit(0)
        mel = self.mel_spec(audio)
        features = safe_log(mel)
        # features torch.Size([2, 100, 284])
        print('features',features.shape)
        exit(0)
        return features


from librosa.filters import mel as librosa_mel_fn
import numpy as np
class MelSpectrogramFeatures(FeatureExtractor):
    def __init__(self, sample_rate=24000, n_fft=1024, hop_length=256, n_mels=100, padding="center"):
        super().__init__()
        
        if padding not in ["center", "same"]:
            raise ValueError("Padding must be 'center' or 'same'.")
        self.padding = padding
        self.mel_spec = torchaudio.transforms.MelSpectrogram(
            sample_rate=sample_rate,
            n_fft=n_fft,
            hop_length=hop_length,
            n_mels=n_mels,
            center=padding == "center",
            power=1,
        )
        # padding================ center
        # print('padding================', padding)
        
        self.sampling_rate = sample_rate
        self.n_fft = n_fft
        self.num_mels = n_mels
        self.hop_size = hop_length
        self.win_size = hop_length * 4
        self.fmax = 12000
        self.fmin = 0
        
        self.MAX_WAV_VALUE = 32768.0
        self.mel_basis = {}
        self.hann_window = {}
        
    def forward(self, y, **kwargs):


        audio = y
        if self.padding == "same":
            # print('same')
            # exit()
            pad = self.mel_spec.win_length - self.mel_spec.hop_length
            audio = torch.nn.functional.pad(audio, (pad // 2, pad // 2), mode="reflect")
        # print('not same')
        # exit()
        # y torch.Size([2, 54432])
        # print('audio', audio.shape)
        # exit(0)
        mel = self.mel_spec(audio)
        features = safe_log(mel)
        # features torch.Size([2, 100, 284])
        # print('features',features.shape)
        # exit(0)
        
        # # y: torch.Size([1, 54432])
        # print('y:',y.shape)
        # exit(0)

        # # y tensor(2.5153e-05, device='cuda:1')
        # # audio2 tensor(7.6761e-10, device='cuda:1')
        # print('y', y[0][0])
        # print('audio2', audio2[0][0]) 
        # exit()
        
        if torch.min(y) < -1.:
            print('min2==', torch.min(y))
        if torch.max(y) > 1.:
            print('max2==', torch.max(y))


        cur_mel = librosa_mel_fn(sr=self.sampling_rate, n_fft=self.n_fft, n_mels=self.num_mels, 
                                 fmin=self.fmin, fmax=self.fmax)
        self.mel_basis[str(self.fmax)+'_'+str(y.device)] = torch.from_numpy(cur_mel).float().to(y.device)
        self.hann_window[str(y.device)] = torch.hann_window(self.win_size).to(y.device)
        # print('raw_y',y.shape)
        
        y = torch.nn.functional.pad(y.unsqueeze(1), (int((self.n_fft-self.hop_size)/2)+ int(self.hop_size/2), 
                                                     int((self.n_fft-self.hop_size)/2)+ int(self.hop_size/2)), mode='reflect')
        
        # pad = self.win_size - self.hop_size
        # y = torch.nn.functional.pad(y, (pad // 2, pad // 2), mode="reflect")
        y = y.squeeze(1)
        # y torch.Size([2, 55606])
        # print('y',y.shape)
        # exit(0)
        # complex tensor as default, then use view_as_real for future pytorch compatibility
        spec = torch.stft(y, self.n_fft, hop_length=self.hop_size, win_length=self.win_size, 
                          window=self.hann_window[str(y.device)],
                        center=False, pad_mode='reflect', normalized=False, onesided=True, return_complex=True)
        # print('spec',spec.shape)
        spec = torch.view_as_real(spec)
        spec = torch.sqrt(spec.pow(2).sum(-1)+(1e-9))

        spec = torch.matmul(self.mel_basis[str(self.fmax)+'_'+str(y.device)], spec)
        features = self.spectral_normalize_torch(spec)

        # # features torch.Size([2, 100, 283])
        # print('features',features.shape)
        # exit(0)
        return features
    
    def dynamic_range_compression(self, x, C=1, clip_val=1e-5):
        return np.log(np.clip(x, a_min=clip_val, a_max=None) * C)

    def dynamic_range_decompression(self, x, C=1):
        return np.exp(x) / C

    def dynamic_range_compression_torch(self, x, C=1, clip_val=1e-5):
        return torch.log(torch.clamp(x, min=clip_val) * C)

    def dynamic_range_decompression_torch(self, x, C=1):
        return torch.exp(x) / C

    def spectral_normalize_torch(self, magnitudes):
        output = self.dynamic_range_compression_torch(magnitudes)
        return output

    def spectral_de_normalize_torch(self, magnitudes):
        output = self.dynamic_range_decompression_torch(magnitudes)
        return output


class EncodecFeatures(FeatureExtractor):
    def __init__(
        self,
        encodec_model: str = "encodec_24khz",
        bandwidths: List[float] = [1.5, 3.0, 6.0, 12.0],
        train_codebooks: bool = False,
    ):
        super().__init__()
        if encodec_model == "encodec_24khz":
            encodec = EncodecModel.encodec_model_24khz
        elif encodec_model == "encodec_48khz":
            encodec = EncodecModel.encodec_model_48khz
        else:
            raise ValueError(
                f"Unsupported encodec_model: {encodec_model}. Supported options are 'encodec_24khz' and 'encodec_48khz'."
            )
        self.encodec = encodec(pretrained=True)
        for param in self.encodec.parameters():
            param.requires_grad = False
        self.num_q = self.encodec.quantizer.get_num_quantizers_for_bandwidth(
            self.encodec.frame_rate, bandwidth=max(bandwidths)
        )
        codebook_weights = torch.cat([vq.codebook for vq in self.encodec.quantizer.vq.layers[: self.num_q]], dim=0)
        self.codebook_weights = torch.nn.Parameter(codebook_weights, requires_grad=train_codebooks)
        self.bandwidths = bandwidths

    @torch.no_grad()
    def get_encodec_codes(self, audio):
        audio = audio.unsqueeze(1)
        emb = self.encodec.encoder(audio)
        codes = self.encodec.quantizer.encode(emb, self.encodec.frame_rate, self.encodec.bandwidth)
        return codes

    def forward(self, audio: torch.Tensor, bandwidth_id: torch.Tensor):
        self.encodec.eval()  # Force eval mode as Pytorch Lightning automatically sets child modules to training mode
        self.encodec.set_target_bandwidth(self.bandwidths[bandwidth_id])
        codes = self.get_encodec_codes(audio)
        # Instead of summing in the loop, it stores subsequent VQ dictionaries in a single `self.codebook_weights`
        # with offsets given by the number of bins, and finally summed in a vectorized operation.
        offsets = torch.arange(
            0, self.encodec.quantizer.bins * len(codes), self.encodec.quantizer.bins, device=audio.device
        )
        embeddings_idxs = codes + offsets.view(-1, 1, 1)
        features = torch.nn.functional.embedding(embeddings_idxs, self.codebook_weights).sum(dim=0)
        return features.transpose(1, 2)
