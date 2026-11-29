"""MB-BE: MobileNetV1 dengan bottleneck-expansion dan residual transition.

Implementasi dari Prasetyo dkk., "Combining MobileNetV1 and Depthwise Separable
convolution bottleneck with Expansion for classifying the freshness of fish
eyes", Information Processing in Agriculture 9 (2022) 485-496, Gambar 3-6:

- enam blok pertama MobileNetV1 (pretrained ImageNet) sebagai backbone;
- DSC-BE: dua depthwise separable convolution, kanal N -> N x BM -> N;
- Residual Transition: depthwise 3x3 pada keluaran blok kini dan sebelumnya,
  digabung, pointwise 1x1, batch norm, ReLU, max pooling 2x2;
- klasifikasi: global average pooling, 1024 neuron, dropout 0,5, keluaran.

Tidak dijelaskan di makalah dan dipilih di sini: urutan BN/ReLU di dalam DSC
(mengikuti MobileNetV1) dan global average pooling sebelum lapisan 1024.
"""
from __future__ import annotations

import torch
from torch import nn

BACKBONE = "mobilenetv1_100"
BOTTLENECK_MULTIPLIER = 0.5


def depthwise_separable(inputs: int, outputs: int) -> nn.Sequential:
    return nn.Sequential(
        nn.Conv2d(inputs, inputs, 3, padding=1, groups=inputs, bias=False),
        nn.BatchNorm2d(inputs),
        nn.ReLU(inplace=True),
        nn.Conv2d(inputs, outputs, 1, bias=False),
        nn.BatchNorm2d(outputs),
        nn.ReLU(inplace=True),
    )


def bottleneck_expansion(channels: int, multiplier: float = BOTTLENECK_MULTIPLIER) -> nn.Sequential:
    narrow = int(channels * multiplier)
    return nn.Sequential(depthwise_separable(channels, narrow), depthwise_separable(narrow, channels))


class ResidualTransition(nn.Module):
    def __init__(self, inputs: int, outputs: int) -> None:
        super().__init__()
        self.current = nn.Conv2d(inputs, inputs, 3, padding=1, groups=inputs, bias=False)
        self.previous = nn.Conv2d(inputs, inputs, 3, padding=1, groups=inputs, bias=False)
        self.merge = nn.Sequential(
            nn.Conv2d(inputs * 2, outputs, 1, bias=False),
            nn.BatchNorm2d(outputs),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
        )

    def forward(self, current: torch.Tensor, previous: torch.Tensor) -> torch.Tensor:
        return self.merge(torch.cat([self.current(current), self.previous(previous)], dim=1))


class MBBE(nn.Module):
    def __init__(self, classes: int, pretrained: bool = True) -> None:
        super().__init__()
        import timm

        base = timm.create_model(BACKBONE, pretrained=pretrained)
        self.backbone = nn.Sequential(base.conv_stem, base.bn1, *base.blocks[:3])
        self.mean = base.pretrained_cfg["mean"]
        self.std = base.pretrained_cfg["std"]
        self.block256 = bottleneck_expansion(256)
        self.transition512 = ResidualTransition(256, 512)
        self.block512 = bottleneck_expansion(512)
        self.transition1024 = ResidualTransition(512, 1024)
        self.block1024 = bottleneck_expansion(1024)
        self.head = nn.Sequential(
            nn.AdaptiveAvgPool2d(1),
            nn.Flatten(),
            nn.Linear(1024, 1024),
            nn.ReLU(inplace=True),
            nn.Dropout(0.5),
            nn.Linear(1024, classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        stem = self.backbone(x)
        first = self.transition512(self.block256(stem), stem)
        second = self.transition1024(self.block512(first), first)
        return self.head(self.block1024(second))
