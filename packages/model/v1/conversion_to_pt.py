import torch
from safetensors.torch import load_file

input_file = "./packages/model/checkpoints/v1/best/discriminator.safetensors"
output_file = "./packages/model/checkpoints/v1/best/discriminator.pt"

state_dict = load_file(input_file)

torch.save(state_dict, output_file)

print(f"Successfully converted {input_file} to {output_file}")
