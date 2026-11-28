import os
import sys
import json
import tempfile
from pyhocon import ConfigFactory


def check_directory(filename):
    os.makedirs(os.path.dirname(os.path.abspath(filename)), exist_ok=True)


def _write_atomic(filename, text):
    check_directory(filename)
    directory = os.path.dirname(os.path.abspath(filename))
    temporary_name = None
    try:
        # 同目录替换可让读取方始终看到完整文件，也保留写入失败前的版本。
        with tempfile.NamedTemporaryFile(
                mode='w', encoding='utf-8', dir=directory,
                prefix='.' + os.path.basename(filename) + '.',
                suffix='.tmp', delete=False) as temporary:
            temporary_name = temporary.name
            temporary.write(text)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_name, filename)
    finally:
        if temporary_name is not None and os.path.exists(temporary_name):
            os.unlink(temporary_name)


def get_json_data(filename, template_json_str):
    check_directory(filename)
    if(os.path.exists(filename) and os.path.getsize(filename) != 0):
        with open(filename, 'r', encoding='utf-8') as j:
            try:
                json_data = json.load(j)
            except Exception as e:
                print(filename, "解析错误：", str(e))
                print("请检查", filename, "信息")

                # # 打开非 user status 文件可能造成问题。
                # # ✨ U****** 不让改 5555~~~
                # if 'user_status.json' in filename:
                #     print("正在尝试修复", filename)
                #     new = []
                #     error_line_index = 8
                #     with open(filename, 'r', encoding='utf-8') as conf:
                #         for line in conf:
                #             new.append(line)
                #         print(new[error_line_index+1])
                #         if '},' in new[error_line_index+1] and '"0":"default"' in new[error_line_index-1]:
                #             print(new[error_line_index-1])
                #             # 一般错误为'        "0":"default"\n' 
                #             new[error_line_index-1] = new[error_line_index-1][:-1]+',\n'
                #             new[error_line_index] = ''
                #             new[error_line_index+1] = ''
                #     with open(filename, 'w', encoding='utf-8') as conf:
                #         for line in new:
                #             conf.write(line)

                exit(-1)
    else:
        json_data = json.loads(template_json_str)
    return json_data


def save_json_data(filename, object_to_save, sort_keys=True):
    text = json.dumps(object_to_save, sort_keys=sort_keys, indent=4,
                      separators=(',', ':'), ensure_ascii=False)
    _write_atomic(filename, text)


def get_conf_file(filename, template_conf_str):
    check_directory(filename)
    if os.path.exists(filename) and os.path.getsize(filename) != 0:
        try:
            conf_obj = ConfigFactory.parse_file(filename)
        except Exception as e:
            print(filename, "解析错误：", str(e))
            print("请检查", filename, "信息")
            exit()
    else:
        save_text_file(filename, template_conf_str)
        conf_obj = get_conf_file(filename, template_conf_str)
    return conf_obj


def save_text_file(filename, text):
    _write_atomic(filename, text)
