"""ResNet-18 architecture used by the music and environmental classifiers."""

import torch
import torch.nn as nn
from torchvision.models import ResNet18_Weights, resnet18


class AudioResNet(nn.Module):
    """ResNet-18 adapted to accept single-channel mel spectrograms.

    Args:
        num_classes: Number of output labels for the target dataset.
        pretrained: Use ImageNet initialization during training. Inference
            should set this to False and load the complete trained checkpoint.
    """

    def __init__(self, num_classes=50, pretrained=True):
        super().__init__()
        weights = ResNet18_Weights.DEFAULT if pretrained else None
        self.resnet = resnet18(weights=weights)

        original_conv = self.resnet.conv1
        mono_conv = nn.Conv2d(
            in_channels=1,
            out_channels=original_conv.out_channels,
            kernel_size=original_conv.kernel_size,
            stride=original_conv.stride,
            padding=original_conv.padding,
            bias=False,
        )

        # Preserve the original pretrained mono-conversion behavior.
        with torch.no_grad():
            mono_conv.weight.copy_(original_conv.weight.mean(dim=1, keepdim=True))
        self.resnet.conv1 = mono_conv

        num_features = self.resnet.fc.in_features
        self.resnet.fc = nn.Sequential(
            nn.Dropout(p=0.3),
            nn.Linear(num_features, num_classes),
        )

    def forward(self, x):
        return self.resnet(x)
