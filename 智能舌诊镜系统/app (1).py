#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RDK 接收服务器 - 监听 8888 端口，接收手机 App 请求
"""
from flask import Flask, request, jsonify
import cv2
import time
import base64
import os
from PIL import Image
import io
from volcenginesdkarkruntime import Ark

# ========== 配置 ==========
ARK_API_KEY = "5c4b93bb-5d32-4249-8668-157b266588e0"
MODEL_ENDPOINT = "ep-20260311122052-86592"
RDK_HOST = "0.0.0.0"
RDK_PORT = 8888

client = Ark(api_key=ARK_API_KEY)
app = Flask(__name__)

# 保存目录
SAVE_DIR = "./tongue_images"
os.makedirs(SAVE_DIR, exist_ok=True)


# ========== 核心功能函数 ==========

def take_photo():
    """
    使用摄像头拍照
    """
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("❌ 无法打开摄像头")
        return None
    
    print("📸 3秒后拍照...")
    for i in range(3, 0, -1):
        print(f"  {i}...")
        time.sleep(1)
    
    ret, frame = cap.read()
    cap.release()
    cv2.destroyAllWindows()
    
    if ret:
        timestamp = int(time.time())
        filepath = os.path.join(SAVE_DIR, f"tongue_{timestamp}.jpg")
        cv2.imwrite(filepath, frame)
        print(f"✅ 拍照成功: {filepath}")
        return filepath
    else:
        print("❌ 拍照失败")
        return None


def analyze_tongue(image_path: str) -> str:
    """
    调用火山引擎 AI 分析舌象
    """
    try:
        print("🧠 AI 分析中...")
        with open(image_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        
        response = client.chat.completions.create(
            model=MODEL_ENDPOINT,
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "分析这张舌象照片，给出中医健康判断和调理建议。包括：舌色、舌苔、舌体形态等观察，以及对应的体质判断和健康建议。"
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{b64}"}
                    }
                ]
            }]
        )
        result = response.choices[0].message.content
        print(f"✅ 分析完成，结果长度: {len(result)}")
        return result
        
    except Exception as e:
        error_msg = f"❌ AI 分析失败: {str(e)}"
        print(error_msg)
        return error_msg


def compress_image_to_base64(image_path: str, max_size: int = 240, quality: int = 60) -> str:
    """
    压缩图片并转为 base64
    """
    try:
        with open(image_path, "rb") as f:
            img = Image.open(io.BytesIO(f.read()))
            img.thumbnail((max_size, max_size))
            buffer = io.BytesIO()
            img.save(buffer, format='JPEG', quality=quality)
            return base64.b64encode(buffer.getvalue()).decode('utf-8')
    except Exception as e:
        print(f"⚠️ 图片压缩失败: {e}")
        return ""


# ========== HTTP API 端点 ==========

@app.route('/ping', methods=['GET', 'POST'])
def ping():
    """
    心跳检测接口
    """
    return jsonify({
        "code": 0,
        "msg": "pong",
        "device": "RDK X5",
        "status": "running",
        "timestamp": int(time.time() * 1000)
    })


@app.route('/status', methods=['GET'])
def status():
    """
    获取 RDK 状态
    """
    return jsonify({
        "code": 0,
        "device": "RDK X5",
        "status": "idle",
        "timestamp": int(time.time() * 1000)
    })


@app.route('/tongue/analyze', methods=['POST'])
def tongue_analyze():
    """
    主接口：舌象分析
    手机 App 发送 POST 请求，RDK 拍照 -> 分析 -> 返回结果
    """
    try:
        client_ip = request.remote_addr
        print("\n" + "=" * 50)
        print(f"📥 收到分析请求 from {client_ip}")
        print(f"⏰ 时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        
        # 1. 拍照
        image_path = take_photo()
        if not image_path:
            return jsonify({
                "code": 1,
                "msg": "拍照失败，请检查摄像头连接",
                "result": "",
                "imageBase64": "",
                "hasImage": False,
                "timestamp": int(time.time() * 1000)
            }), 500
        
        # 2. AI 分析
        result = analyze_tongue(image_path)
        
        # 3. 压缩图片用于返回
        img_base64 = compress_image_to_base64(image_path)
        
        # 4. 构建响应
        response_data = {
            "code": 0,
            "msg": "success",
            "result": result[:2000] if len(result) > 2000 else result,
            "imageBase64": img_base64[:8000] if img_base64 else "",
            "hasImage": bool(img_base64),
            "timestamp": int(time.time() * 1000),
            "savedPath": image_path
        }
        
        print(f"📤 响应大小: {len(str(response_data))} 字节")
        print("=" * 50)
        
        return jsonify(response_data)
        
    except Exception as e:
        error_msg = f"服务器错误: {str(e)}"
        print(f"❌ {error_msg}")
        return jsonify({
            "code": 1,
            "msg": error_msg,
            "result": "",
            "imageBase64": "",
            "hasImage": False,
            "timestamp": int(time.time() * 1000)
        }), 500


@app.route('/tongue/analyze_with_image', methods=['POST'])
def tongue_analyze_with_image():
    """
    备用接口：接收手机上传的图片进行分析
    请求体: {"imageBase64": "base64encodedstring"}
    """
    try:
        print("\n" + "=" * 50)
        print("📥 收到图片上传分析请求")
        
        data = request.get_json()
        if not data or 'imageBase64' not in data:
            return jsonify({
                "code": 1,
                "msg": "缺少 imageBase64 字段",
                "result": ""
            }), 400
        
        # 解码图片
        img_data = base64.b64decode(data['imageBase64'])
        timestamp = int(time.time())
        image_path = os.path.join(SAVE_DIR, f"uploaded_{timestamp}.jpg")
        
        with open(image_path, 'wb') as f:
            f.write(img_data)
        
        print(f"💾 图片已保存: {image_path}")
        
        # 分析
        result = analyze_tongue(image_path)
        
        # 压缩后返回（可选）
        img_base64 = compress_image_to_base64(image_path)
        
        return jsonify({
            "code": 0,
            "msg": "success",
            "result": result[:2000],
            "imageBase64": img_base64[:5000],
            "hasImage": True,
            "timestamp": int(time.time() * 1000)
        })
        
    except Exception as e:
        print(f"❌ 处理失败: {e}")
        return jsonify({
            "code": 1,
            "msg": f"处理失败: {str(e)}",
            "result": ""
        }), 500


@app.route('/tongue/result', methods=['POST'])
def receive_tongue_result():
    """
    接收外部发送的舌象结果（双向通信时使用）
    如果其他设备要主动推送结果到 RDK
    """
    try:
        data = request.get_json()
        if not data:
            return jsonify({"code": 1, "msg": "无数据"}), 400
        
        msg_type = data.get('msgType', 'UNKNOWN')
        result = data.get('result', '')
        
        print(f"\n📥 收到外部结果 [{msg_type}]")
        print(f"📝 内容: {result[:100]}...")
        
        # 保存到文件
        timestamp = int(time.time())
        with open(f"{SAVE_DIR}/result_{timestamp}.txt", 'w', encoding='utf-8') as f:
            f.write(result)
        
        # 如果有图片也保存
        if data.get('hasImage') and 'imageBase64' in data:
            img_data = base64.b64decode(data['imageBase64'])
            with open(f"{SAVE_DIR}/result_{timestamp}.jpg", 'wb') as f:
                f.write(img_data)
            print(f"🖼️ 图片已保存")
        
        return jsonify({
            "code": 0,
            "msg": "received",
            "timestamp": int(time.time() * 1000)
        })
        
    except Exception as e:
        return jsonify({"code": 1, "msg": str(e)}), 500


# ========== 启动 ==========

if __name__ == "__main__":
    print("🚀 RDK 舌象接收服务器启动")
    print("=" * 50)
    print(f"📡 监听地址: http://{RDK_HOST}:{RDK_PORT}")
    print("\n可用 API 端点:")
    print(f"  GET  http://<rdk-ip>:{RDK_PORT}/ping                  - 心跳检测")
    print(f"  GET  http://<rdk-ip>:{RDK_PORT}/status                - 获取状态")
    print(f"  POST http://<rdk-ip>:{RDK_PORT}/tongue/analyze        - 拍照分析（主接口）")
    print(f"  POST http://<rdk-ip>:{RDK_PORT}/tongue/analyze_with_image - 上传图片分析")
    print(f"  POST http://<rdk-ip>:{RDK_PORT}/tongue/result         - 接收外部结果")
    print("=" * 50)
    print("等待手机 App 连接...\n")
    
    # 启动服务器
    app.run(
        host=RDK_HOST,
        port=RDK_PORT,
        debug=False,
        threaded=True  # 支持多线程并发
    )