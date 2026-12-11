import os
import sys
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader
import math

import transformers

from vocos.discriminators import MultiPeriodDiscriminator, MultiResolutionDiscriminator
from vocos.feature_extractors import FeatureExtractor
from vocos.heads import FourierHead

from vocos.loss import DiscriminatorLoss, GeneratorLoss, FeatureMatchingLoss, MelSpecReconstructionLoss
from vocos.models import Backbone
from meldataset import Vocos_Dataset,vocos_collate_fn
from vocoder_vocos import Vocoder_Vocos


from data_io import  read_txt_to_list_dict


device = torch.device('cuda')


global g_itr_num
g_itr_num = 0


def mel_coeff_decay(step, config):
    max_steps = config['epochs'] * config['steps_per_epoch'] // 2
    if step < config['warmup_steps']:
        return 1.0
    progress = (step - config['warmup_steps']) / max(1, max_steps - config['warmup_steps'])
    return max(0.0, 0.5 * (1.0 + math.cos(math.pi * 0.5 * 2.0 * progress)))



def train_model(model, train_loader, config):
    global g_itr_num


    g_multiperioddisc = MultiPeriodDiscriminator().to(device)
    g_multiresddisc = MultiResolutionDiscriminator().to(device)
    
    g_disc_loss = DiscriminatorLoss().to(device)
    g_gen_loss = GeneratorLoss().to(device)
    g_feat_matching_loss = FeatureMatchingLoss().to(device)
    g_melspec_loss = MelSpecReconstructionLoss(sample_rate=16000).to(device)
    
    g_mel_loss_coeff = 45
    g_train_discriminator = False
    

    # Initialize optimizers
    disc_params = list(g_multiperioddisc.parameters()) + list(g_multiresddisc.parameters())
    gen_params = list(model.feature_extractor.parameters()) + list(model.backbone.parameters()) + list(model.head.parameters())
    
    opt_disc = optim.AdamW(disc_params, lr=config['lr'])
    opt_gen = optim.AdamW(gen_params, lr=config['lr'])
    
    # Move model to device


    model = model.to(device)
    model.train()
    
    for epoch in range(10000):
        
        for i, batch in enumerate(train_loader):

            in_wav_tensor, in_mel_tensor = batch

            in_wav_tensor = in_wav_tensor.squeeze(1).to(device)
            in_mel_tensor = in_mel_tensor.to(device)


            #
# in_wav_tensor= torch.Size([8, 1, 24576]) ,in_mel_tensor= torch.Size([8, 100, 128])
            # print("in_wav_tensor=",in_wav_tensor.shape,",in_mel_tensor=",in_mel_tensor.shape)
            # exit(0)

            #

            step = epoch * len(train_loader) + i

            # Update whether to train discriminator
            # g_train_discriminator = (step >= config['pretrain_mel_steps'])
            g_train_discriminator = True
 

            # Train discriminator
            if g_train_discriminator:
                opt_disc.zero_grad()

                audio_hat = model(in_mel_tensor)

                # syn_audio= torch.Size([8, 1, 24384])
                # print("syn_audio=",audio_hat.shape)

                # Multi-period discriminator
                real_score_mp, gen_score_mp, _, _ = g_multiperioddisc(in_wav_tensor, audio_hat.detach().clone())
                loss_mp = g_disc_loss(real_score_mp, gen_score_mp)[0] / len(real_score_mp)
                
                # Multi-resolution discriminator
                real_score_mrd, gen_score_mrd, _, _ = g_multiresddisc(in_wav_tensor, audio_hat.detach().clone())
                loss_mrd = g_disc_loss(real_score_mrd, gen_score_mrd)[0] / len(real_score_mrd)
                
                disc_loss = loss_mp + config['mrd_loss_coeff'] * loss_mrd
                disc_loss.backward()
                opt_disc.step()

            
            # Train generator
            opt_gen.zero_grad()
            audio_hat = model(in_mel_tensor)

            if g_train_discriminator:
                # Generator losses
                _, gen_score_mp, fmap_rs_mp, fmap_gs_mp = g_multiperioddisc(in_wav_tensor, audio_hat.detach().clone())
                loss_gen_mp = g_gen_loss(gen_score_mp)[0] / len(gen_score_mp)
                
                _, gen_score_mrd, fmap_rs_mrd, fmap_gs_mrd = g_multiresddisc(in_wav_tensor, audio_hat.detach().clone())
                loss_gen_mrd = g_gen_loss(gen_score_mrd)[0] / len(gen_score_mrd)
                
                # Feature matching losses
                loss_fm_mp = g_feat_matching_loss(fmap_rs_mp, fmap_gs_mp) / len(fmap_rs_mp)
                loss_fm_mrd = g_feat_matching_loss(fmap_rs_mrd, fmap_gs_mrd) / len(fmap_rs_mrd)
            else:
                loss_gen_mp = loss_gen_mrd = loss_fm_mp = loss_fm_mrd = 0

            # Mel-spectrogram loss
            mel_loss = g_melspec_loss(audio_hat, in_wav_tensor)

            # Total generator loss
            gen_loss = (loss_gen_mp + config['mrd_loss_coeff'] * loss_gen_mrd +
                    loss_fm_mp + config['mrd_loss_coeff'] * loss_fm_mrd +
                    g_mel_loss_coeff * mel_loss)

            gen_loss.backward()
            opt_gen.step()



            g_itr_num += 1
            
            # Print training progress
            if g_itr_num % 10 == 0:
                print(f'g_itr_num={g_itr_num}, '
                      f'Gen Loss: {gen_loss.item():.4f}, Mel Loss: {mel_loss.item():.4f}, dis_loss={disc_loss.item():.4f}')
        
        
            # Save checkpoint
            if g_itr_num % 500 == 0:
                out_name = "vocos_{0:06d}".format(int(g_itr_num / 100))
                out_name_path = os.path.join("model_dir",out_name + ".ckpt")
                #
                torch.save(model.state_dict(), out_name_path)
                #
                out_dis_name = "vocos_dis_{0:06d}".format(int(g_itr_num / 100))
                out_dis_name_path = os.path.join("model_dir",out_dis_name + ".ckpt")
                #
                discriminators_state = {
                    'multiperiod': g_multiperioddisc.state_dict(),
                    'multiresolution': g_multiresddisc.state_dict(),
                }

                # 保存到单个文件
                torch.save(discriminators_state, out_dis_name_path)









# Example usage
if __name__ == "__main__":


    m_path_vocos = "/data_02/kdw_tts/vocos_mel24k_wav16k_portuguese/m_vocos/last.bin"
    config_path = "/data_02/kdw_tts/vocos_mel24k_wav16k_portuguese/m_vocos/config.yaml"
    train_path = "/data_02/data_brazil_portuguese/record_2spk_20250811/train_vocos.txt"

    train_list_dict = read_txt_to_list_dict(train_path)


    model = Vocoder_Vocos.from_pretrained(config_path=config_path, model_bin_path=m_path_vocos).to(device)
    

    train_dataset = Vocos_Dataset(train_list_dict)

    train_loader = DataLoader(train_dataset, batch_size=8, shuffle=False, collate_fn=vocos_collate_fn)

    
    # Training configuration
    config = {
        'epochs': 100,
        'lr': 0.0002,
        'mel_loss_coeff': 45,
        'mrd_loss_coeff': 1.0,
        'pretrain_mel_steps': 0,
        'decay_mel_coeff': False,
        'warmup_steps': 0,
        'save_interval': 10,
        'steps_per_epoch': len(train_loader)
    }
    
    # Load checkpoint if exists
    
    if(os.path.exists(m_path_vocos)):
        print("load_model=",m_path_vocos)
        model.load_state_dict(torch.load(m_path_vocos,weights_only=True))

    
    # Start training
    train_model(model, train_loader, config)
