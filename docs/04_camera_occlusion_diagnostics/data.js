const report = {
  "model": "openai/clip-vit-base-patch32",
  "revision": "3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268",
  "device": "cuda",
  "hardware": "NVIDIA GeForce RTX 5090",
  "torch": "2.9.1+cu128",
  "cuda": "12.8",
  "validated_at": "2026-12-28T03:25:19+08:00",
  "total": 6,
  "correct": 6,
  "accuracy": 1.0,
  "results": [
    {
      "point": "上游河道",
      "width": 1280,
      "height": 720,
      "fault": "正常",
      "reason": "未触发图像或信号异常阈值",
      "metrics": {
        "brightness": 111.48622777777778,
        "p95": 244.0,
        "dynamic_range": 246.0,
        "valid_pct": 94.4388888888889,
        "lab_a": -4.632577777777769,
        "lab_b": 9.152933333333351,
        "color_shift": 10.258506980628574,
        "rgb_corr": [
          0.9949375987052917,
          0.981069803237915,
          0.9797396659851074
        ],
        "saturation_pct": 0.1991666666666667,
        "sharpness": 1464.4979248046875,
        "frames": 1,
        "fps": null,
        "mae": null,
        "ssim": null,
        "freeze_s": 0,
        "freeze_start_s": null,
        "occlusion_pct": 0.0,
        "clip_pct": 99.94340538978577
      },
      "clip_label": "正常",
      "clip_scores": {
        "正常": 0.9994340538978577,
        "蜘蛛网遮挡": 8.161495316016953e-06,
        "杂草遮挡": 0.00020035867055412382,
        "黑屏故障": 4.94841588078998e-05,
        "色彩异常": 0.0003078467561863363
      },
      "order": null,
      "file": "river.jpg",
      "station": "CAM-01",
      "expected": "正常",
      "correct": true,
      "origin": "实拍",
      "elapsed_ms": 264.11,
      "key": "river"
    },
    {
      "point": "水库坝前",
      "width": 1280,
      "height": 720,
      "fault": "蜘蛛网遮挡",
      "reason": "局部纹理与遮挡语义一致",
      "metrics": {
        "brightness": 77.03413611111111,
        "p95": 181.0,
        "dynamic_range": 206.0,
        "valid_pct": 100.0,
        "lab_a": -5.555811111111112,
        "lab_b": 4.673525000000012,
        "color_shift": 7.260087673573288,
        "rgb_corr": [
          0.9512071013450623,
          0.3887620270252228,
          0.46197575330734253
        ],
        "saturation_pct": 0.1297222222222222,
        "sharpness": 2758.344482421875,
        "frames": 1,
        "fps": null,
        "mae": null,
        "ssim": null,
        "freeze_s": 0,
        "freeze_start_s": null,
        "occlusion_pct": 31.319335937499996,
        "clip_pct": 99.95504021644592
      },
      "clip_label": "蜘蛛网遮挡",
      "clip_scores": {
        "正常": 7.908020620561729e-07,
        "蜘蛛网遮挡": 0.9995504021644592,
        "杂草遮挡": 0.00041481683729216456,
        "黑屏故障": 2.3053831682773307e-05,
        "色彩异常": 1.0965330147882923e-05
      },
      "order": {
        "id": "WO-2026-5508698650",
        "point": "水库坝前",
        "fault": "蜘蛛网遮挡",
        "level": "黄色预警",
        "advice": "清理防护罩蛛网，擦拭镜面并复核视野。",
        "sla_h": 8,
        "triggered_at": "2026-12-28T03:25:19+08:00",
        "due_at": "2026-12-28T11:25:19+08:00",
        "status": "待派单",
        "history": [
          {
            "status": "待派单",
            "at": "2026-12-28T03:25:19+08:00"
          }
        ]
      },
      "file": "web.jpg",
      "station": "CAM-02",
      "expected": "蜘蛛网遮挡",
      "correct": true,
      "origin": "实拍",
      "elapsed_ms": 85.12,
      "key": "web"
    },
    {
      "point": "堤岸巡查",
      "width": 1280,
      "height": 720,
      "fault": "杂草遮挡",
      "reason": "局部纹理与遮挡语义一致",
      "metrics": {
        "brightness": 88.03790277777777,
        "p95": 161.0,
        "dynamic_range": 171.0,
        "valid_pct": 96.94166666666668,
        "lab_a": -28.19774722222222,
        "lab_b": 41.31428611111113,
        "color_shift": 50.01982792132627,
        "rgb_corr": [
          0.9688437581062317,
          0.7315315008163452,
          0.6397228240966797
        ],
        "saturation_pct": 24.20583333333333,
        "sharpness": 1025.252197265625,
        "frames": 1,
        "fps": null,
        "mae": null,
        "ssim": null,
        "freeze_s": 0,
        "freeze_start_s": null,
        "occlusion_pct": 96.34375,
        "clip_pct": 99.92314577102661
      },
      "clip_label": "杂草遮挡",
      "clip_scores": {
        "正常": 0.0002794578031171113,
        "蜘蛛网遮挡": 0.0003651705337688327,
        "杂草遮挡": 0.9992314577102661,
        "黑屏故障": 6.587331154150888e-05,
        "色彩异常": 5.8061847084900364e-05
      },
      "order": {
        "id": "WO-2026-C6FE0C5C33",
        "point": "堤岸巡查",
        "fault": "杂草遮挡",
        "level": "橙色预警",
        "advice": "修剪镜头前枝叶，复核河道监测范围。",
        "sla_h": 4,
        "triggered_at": "2026-12-28T03:25:19+08:00",
        "due_at": "2026-12-28T07:25:19+08:00",
        "status": "待派单",
        "history": [
          {
            "status": "待派单",
            "at": "2026-12-28T03:25:19+08:00"
          }
        ]
      },
      "file": "grass.jpg",
      "station": "CAM-03",
      "expected": "杂草遮挡",
      "correct": true,
      "origin": "实拍",
      "elapsed_ms": 108.09,
      "key": "grass"
    },
    {
      "point": "泵站前池",
      "width": 1280,
      "height": 720,
      "fault": "黑屏故障",
      "reason": "暗场且有效像素不足",
      "metrics": {
        "brightness": 0.0,
        "p95": 0.0,
        "dynamic_range": 0.0,
        "valid_pct": 0.0,
        "lab_a": 0.0,
        "lab_b": 0.0,
        "color_shift": 0.0,
        "rgb_corr": [
          0.0,
          0.0,
          0.0
        ],
        "saturation_pct": 0.0,
        "sharpness": 0.0,
        "frames": 1,
        "fps": null,
        "mae": null,
        "ssim": null,
        "freeze_s": 0,
        "freeze_start_s": null,
        "occlusion_pct": 0.0,
        "clip_pct": 86.95675134658813
      },
      "clip_label": "黑屏故障",
      "clip_scores": {
        "正常": 0.021781740710139275,
        "蜘蛛网遮挡": 0.015828534960746765,
        "杂草遮挡": 0.027380257844924927,
        "黑屏故障": 0.8695675134658813,
        "色彩异常": 0.06544197350740433
      },
      "order": {
        "id": "WO-2026-B0196FBB9D",
        "point": "泵站前池",
        "fault": "黑屏故障",
        "level": "红色告警",
        "advice": "核查供电、视频链路及编码器，恢复图像后复核。",
        "sla_h": 1,
        "triggered_at": "2026-12-28T03:25:19+08:00",
        "due_at": "2026-12-28T04:25:19+08:00",
        "status": "待派单",
        "history": [
          {
            "status": "待派单",
            "at": "2026-12-28T03:25:19+08:00"
          }
        ]
      },
      "file": "black.png",
      "station": "CAM-04",
      "expected": "黑屏故障",
      "correct": true,
      "origin": "信号故障注入",
      "elapsed_ms": 58.67,
      "key": "black"
    },
    {
      "point": "引水渠首",
      "width": 1280,
      "height": 720,
      "fault": "色彩异常",
      "reason": "极端饱和或通道颜色分布异常",
      "metrics": {
        "brightness": 46.94647777777778,
        "p95": 107.0,
        "dynamic_range": 108.0,
        "valid_pct": 82.63305555555556,
        "lab_a": 47.6869388888889,
        "lab_b": -23.179258333333323,
        "color_shift": 53.021902620294824,
        "rgb_corr": [
          0.9878671765327454,
          0.981069803237915,
          0.972668468952179
        ],
        "saturation_pct": 78.57666666666667,
        "sharpness": 283.4159240722656,
        "frames": 1,
        "fps": null,
        "mae": null,
        "ssim": null,
        "freeze_s": 0,
        "freeze_start_s": null,
        "occlusion_pct": 0.0,
        "clip_pct": 82.97579288482666
      },
      "clip_label": "色彩异常",
      "clip_scores": {
        "正常": 0.1692737489938736,
        "蜘蛛网遮挡": 5.6909928389359266e-05,
        "杂草遮挡": 5.141706787981093e-05,
        "黑屏故障": 0.0008599681896157563,
        "色彩异常": 0.8297579288482666
      },
      "order": {
        "id": "WO-2026-ABC892DAB5",
        "point": "引水渠首",
        "fault": "色彩异常",
        "level": "橙色预警",
        "advice": "检查通道接线、白平衡与编码设置，复核色彩。",
        "sla_h": 4,
        "triggered_at": "2026-12-28T03:25:19+08:00",
        "due_at": "2026-12-28T07:25:19+08:00",
        "status": "待派单",
        "history": [
          {
            "status": "待派单",
            "at": "2026-12-28T03:25:19+08:00"
          }
        ]
      },
      "file": "cast.png",
      "station": "CAM-05",
      "expected": "色彩异常",
      "correct": true,
      "origin": "信号故障注入",
      "elapsed_ms": 73.02,
      "key": "cast"
    },
    {
      "point": "泄洪闸下游",
      "width": 640,
      "height": 360,
      "fault": "假在线冻结",
      "reason": "连续帧近乎相同，缺少自然噪声抖动",
      "metrics": {
        "brightness": 110.744375,
        "p95": 244.0,
        "dynamic_range": 247.0,
        "valid_pct": 94.20095486111111,
        "lab_a": -4.366241319444441,
        "lab_b": 9.029587673611104,
        "color_shift": 10.029831345294571,
        "rgb_corr": [
          0.9954246878623962,
          0.9817371964454651,
          0.9804664850234985
        ],
        "saturation_pct": 0.8446180555555556,
        "sharpness": 1586.093017578125,
        "frames": 60,
        "fps": 10.0,
        "static_run_s": [
          0.0,
          0.2,
          0.3,
          0.4,
          0.5,
          0.6,
          0.7,
          0.8,
          0.9,
          1.0,
          1.1,
          1.2,
          1.3,
          1.4,
          1.5,
          1.6,
          1.7,
          1.8,
          1.9,
          2.0,
          2.1,
          2.2,
          2.3,
          2.4,
          2.5,
          2.6,
          2.7,
          2.8,
          2.9,
          3.0,
          3.1,
          3.2,
          3.3,
          3.4,
          3.5,
          3.6,
          3.7,
          3.8,
          3.9,
          4.0,
          4.1,
          4.2,
          4.3,
          4.4,
          4.5,
          4.6,
          4.7,
          4.8,
          4.9,
          5.0,
          5.1,
          5.2,
          5.3,
          5.4,
          5.5,
          5.6,
          5.7,
          5.8,
          5.9,
          6.0
        ],
        "mae": 0.0,
        "ssim": 1.0,
        "freeze_s": 6.0,
        "freeze_start_s": 0.0,
        "occlusion_pct": 0.0,
        "clip_pct": 99.95131492614746
      },
      "clip_label": "正常",
      "clip_scores": {
        "正常": 0.9995131492614746,
        "蜘蛛网遮挡": 2.930018126789946e-06,
        "杂草遮挡": 0.00021002836001571268,
        "黑屏故障": 4.7667708713561296e-05,
        "色彩异常": 0.0002261550835100934
      },
      "order": {
        "id": "WO-2026-846F5C8ABE",
        "point": "泄洪闸下游",
        "fault": "假在线冻结",
        "level": "红色告警",
        "advice": "重连视频流，检查编码器并确认连续帧恢复更新。",
        "sla_h": 1,
        "triggered_at": "2026-12-28T03:25:19+08:00",
        "due_at": "2026-12-28T04:25:19+08:00",
        "status": "待派单",
        "history": [
          {
            "status": "待派单",
            "at": "2026-12-28T03:25:19+08:00"
          }
        ]
      },
      "file": "freeze.mp4",
      "station": "CAM-06",
      "expected": "假在线冻结",
      "correct": true,
      "origin": "信号故障注入",
      "elapsed_ms": 157.56,
      "key": "freeze"
    }
  ],
  "sources": [
    {
      "key": "river",
      "scene": "河道",
      "work": "Azusa River 02.jpg",
      "author": "Σ64",
      "page": "https://commons.wikimedia.org/wiki/File:Azusa_River_02.jpg",
      "original": "https://upload.wikimedia.org/wikipedia/commons/f/f9/Azusa_River_02.jpg",
      "sha256": "814c0d3fa8eb26002b6a1aac627d62e8ddd5c7f69d0f357042d91ac13a230bad",
      "license": "CC BY 3.0",
      "license_url": "https://creativecommons.org/licenses/by/3.0/"
    },
    {
      "key": "web",
      "scene": "露珠蜘蛛网",
      "work": "SpiderWebWithDew.jpg",
      "author": "Abhijitsmiles",
      "page": "https://commons.wikimedia.org/wiki/File:SpiderWebWithDew.jpg",
      "original": "https://upload.wikimedia.org/wikipedia/commons/e/e3/SpiderWebWithDew.jpg",
      "sha256": "f7fd66fdd14761c1ff4b2cf81e211908666f90fae4785e64af423708c17b0a15",
      "license": "CC BY 3.0",
      "license_url": "https://creativecommons.org/licenses/by/3.0/"
    },
    {
      "key": "grass",
      "scene": "枝叶近景",
      "work": "Grass Close Up.jpg",
      "author": "Dr. Chinchu C.",
      "page": "https://commons.wikimedia.org/wiki/File:Grass_Close_Up.jpg",
      "original": "https://upload.wikimedia.org/wikipedia/commons/9/90/Grass_Close_Up.jpg",
      "sha256": "d63221758584b7be0fda50cc323ee3ec56aef6afc79befe10dadc37b047ddad4",
      "license": "CC BY-SA 4.0",
      "license_url": "https://creativecommons.org/licenses/by-sa/4.0/"
    }
  ],
  "colors": {
    "正常": "#15803D",
    "蓝色预警": "#1D4ED8",
    "黄色预警": "#B45309",
    "橙色预警": "#C2410C",
    "红色告警": "#B91C1C"
  },
  "states": [
    "待派单",
    "已派单",
    "处理中",
    "复核通过"
  ]
};
