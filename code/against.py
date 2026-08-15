#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import subprocess
import re
import time
import ctypes
import shutil
import glob

# ========== 管理员权限检查 ==========
def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False

def run_as_admin():
    if is_admin():
        return True
    # 重新以管理员身份启动
    script = os.path.abspath(sys.argv[0])
    params = ' '.join([f'"{arg}"' for arg in sys.argv[1:]])
    try:
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, f'"{script}" {params}', None, 1
        )
        sys.exit(0)
    except:
        print("提权失败，请手动以管理员身份运行。")
        sys.exit(1)

# ========== 工具函数 ==========
def log(msg):
    print(f"[消杀] {msg}")

def unset_attributes(path):
    """取消隐藏、系统、只读属性"""
    try:
        subprocess.run(f'attrib -h -s -r "{path}"', shell=True, check=False)
    except:
        pass

def delete_file_safe(path):
    """安全删除文件，先取消属性再删除"""
    if not os.path.exists(path):
        return False
    try:
        unset_attributes(path)
        os.remove(path)
        log(f"已删除文件: {path}")
        return True
    except Exception as e:
        log(f"删除文件失败 {path}: {e}")
        return False

def delete_folder_safe(path):
    """删除文件夹及其内容"""
    if not os.path.exists(path):
        return False
    try:
        unset_attributes(path)
        shutil.rmtree(path, ignore_errors=True)
        log(f"已删除文件夹: {path}")
        return True
    except Exception as e:
        log(f"删除文件夹失败 {path}: {e}")
        return False

# ========== 主要消杀步骤 ==========
def kill_rat():
    log("=== 开始消杀 RAT 病毒 ===")

    # 1. 查询并解析计划任务
    task_name = "XWeixin4Update"
    task_cmd = None
    virus_path = None

    log(f"查询计划任务: {task_name}")
    try:
        # 使用 schtasks /query 获取命令
        cmd = f'schtasks /query /tn "{task_name}" /fo csv /v'
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            lines = result.stdout.strip().splitlines()
            if len(lines) >= 2:
                # CSV 格式，查找 "Task to Run" 列
                header = lines[0].split(',')
                # 找到 "Task to Run" 列索引（可能有引号）
                for idx, col in enumerate(header):
                    col_clean = col.strip('"')
                    if col_clean == "Task to Run":
                        target_idx = idx
                        break
                else:
                    target_idx = -1
                if target_idx != -1:
                    # 获取第二行数据
                    data = lines[1].split(',')
                    if len(data) > target_idx:
                        raw = data[target_idx].strip('"')
                        # 提取引号内的路径
                        # 如果命令中包含 pythonw.exe，则病毒文件是第二个参数
                        if raw.lower().startswith('"pythonw.exe"') or raw.lower().startswith('pythonw.exe'):
                            # 格式: pythonw.exe "C:\Windows\xxx.py"
                            parts = raw.split('"')
                            if len(parts) >= 3:
                                virus_path = parts[1]  # 第二个引号内的内容
                            else:
                                # 尝试正则
                                match = re.search(r'pythonw\.exe\s+"([^"]+)"', raw, re.I)
                                if match:
                                    virus_path = match.group(1)
                        else:
                            # 直接是 exe 路径（可能带引号）
                            match = re.search(r'"([^"]+\.exe)"', raw)
                            if match:
                                virus_path = match.group(1)
                            else:
                                # 可能是没有引号的情况
                                parts = raw.split()
                                if parts and (parts[0].endswith('.exe') or parts[0].endswith('.py')):
                                    virus_path = parts[0]
                        if virus_path and os.path.exists(virus_path):
                            log(f"定位到病毒文件: {virus_path}")
                        else:
                            log(f"解析出的路径无效或不存在: {virus_path}")
                            virus_path = None
        else:
            log("计划任务不存在或查询失败，可能病毒未安装")
    except Exception as e:
        log(f"查询计划任务异常: {e}")

    # 2. 终止病毒进程（如果找到路径）
    if virus_path:
        # 提取文件名
        virus_name = os.path.basename(virus_path)
        log(f"尝试终止进程: {virus_name}")
        try:
            subprocess.run(f'taskkill /f /im "{virus_name}"', shell=True, check=False)
            time.sleep(1)
        except:
            pass
        # 如果病毒是 python 脚本，可能由 python.exe 运行，但比较难定位，不过计划任务已经终止，新进程不会再启动

    # 3. 删除病毒文件
    if virus_path:
        delete_file_safe(virus_path)
        # 可能还有其他副本（比如当前目录下的原始文件），但不确定，可以搜索
        # 搜索 System32 下所有 exe/py 文件？风险高，不搜索。

    # 4. 删除计划任务
    log(f"删除计划任务: {task_name}")
    try:
        subprocess.run(f'schtasks /delete /tn "{task_name}" /f', shell=True, check=True)
        log("计划任务已删除")
    except:
        log("删除计划任务失败，可能不存在")

    # 5. 搜索并删除配置文件 ipscfg.json 和日志文件 debug.log
    log("搜索并删除配置文件 (ipscfg.json) 和日志文件 (debug.log)...")
    # 搜索所有本地驱动器（C: D: 等），但限于常见目录提高效率
    search_dirs = []
    # 系统盘
    system_drive = os.environ.get('SystemDrive', 'C:')
    search_dirs.append(os.path.join(system_drive, 'Windows'))
    search_dirs.append(os.path.join(system_drive, 'Users'))
    search_dirs.append(os.path.join(system_drive, 'ProgramData'))
    # 当前用户目录
    user_profile = os.environ.get('USERPROFILE', '')
    if user_profile:
        search_dirs.append(user_profile)
    # 当前脚本所在目录
    search_dirs.append(os.path.dirname(os.path.abspath(__file__)))

    # 去重
    search_dirs = list(set(search_dirs))

    targets = ['ipscfg.json', 'debug.log']
    for root_dir in search_dirs:
        if not os.path.exists(root_dir):
            continue
        for target in targets:
            pattern = os.path.join(root_dir, '**', target)
            for fpath in glob.glob(pattern, recursive=True):
                if os.path.isfile(fpath):
                    delete_file_safe(fpath)

    # 额外：检查 System32 目录下有没有隐藏的 .exe 或 .py 文件？风险大，跳过。

    log("=== 消杀完成 ===")

if __name__ == "__main__":
    # 提权
    if not is_admin():
        print("请求管理员权限...")
        run_as_admin()
    else:
        kill_rat()