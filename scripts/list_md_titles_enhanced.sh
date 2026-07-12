#!/bin/bash

# 增强版脚本：汇总列出所有 .md 文档的标题和路径
# 功能：扫描目录、提取标题、统计信息、支持过滤
# 用法：./scripts/list_md_titles_enhanced.sh [选项] [目录路径]

set -euo pipefail

# 默认参数
TARGET_DIR="."
SHOW_STATS=true
FILTER=""
OUTPUT_FORMAT="tree"  # tree, json, csv

# 解析命令行参数
while [[ $# -gt 0 ]]; do
    case $1 in
        -d|--directory)
            TARGET_DIR="$2"
            shift 2
            ;;
        -f|--filter)
            FILTER="$2"
            shift 2
            ;;
        --json)
            OUTPUT_FORMAT="json"
            shift
            ;;
        --csv)
            OUTPUT_FORMAT="csv"
            shift
            ;;
        --no-stats)
            SHOW_STATS=false
            shift
            ;;
        -h|--help)
            echo "用法: $0 [选项] [目录路径]"
            echo ""
            echo "选项:"
            echo "  -d, --directory <路径>    指定要扫描的目录（默认：当前目录）"
            echo "  -f, --filter <关键词>    只显示包含关键词的标题"
            echo "  --json                   输出为 JSON 格式"
            echo "  --csv                    输出为 CSV 格式"
            echo "  --no-stats               不显示统计信息"
            echo "  -h, --help               显示帮助信息"
            echo ""
            echo "示例:"
            echo "  $0                              # 扫描当前目录"
            echo "  $0 -d ./openclaw-infra          # 扫描指定目录"
            echo "  $0 -f \"实验手册\"                  # 只显示包含'实验手册'的标题"
            echo "  $0 --json > md_docs.json         # 输出为 JSON 文件"
            exit 0
            ;;
        *)
            if [[ -d "$1" ]]; then
                TARGET_DIR="$1"
            else
                echo "❌ 错误：目录 '$1' 不存在"
                exit 1
            fi
            shift
            ;;
    esac
done

# 检查目录是否存在
if [[ ! -d "$TARGET_DIR" ]]; then
    echo "❌ 错误：目录 '$TARGET_DIR' 不存在"
    exit 1
fi

# 收集所有 .md 文件信息
declare -a md_files
declare -a md_titles
declare -a md_paths

total_files=0
files_with_titles=0
files_without_titles=0

while IFS= read -r -d '' md_file; do
    # 提取第一个一级标题（# 标题）
    first_title=$(grep -m 1 "^# " "$md_file" 2>/dev/null || echo "")

    # 清理标题格式（去掉 # 和空格）
    if [[ -n "$first_title" ]]; then
        title_clean=$(echo "$first_title" | sed 's/^#\+ *//')
        ((files_with_titles++))
    else
        title_clean="无标题"
        ((files_without_titles++))
    fi

    # 计算相对路径
    rel_path="${md_file#$TARGET_DIR/}"
    if [[ "$rel_path" == "$md_file" ]]; then
        rel_path="${md_file#./}"
    fi

    # 应用过滤条件
    if [[ -n "$FILTER" ]]; then
        if [[ ! "$title_clean" =~ $FILTER ]] && [[ ! "$rel_path" =~ $FILTER ]]; then
            continue
        fi
    fi

    md_files+=("$md_file")
    md_titles+=("$title_clean")
    md_paths+=("$rel_path")
    ((total_files++))

done < <(find "$TARGET_DIR" -type f -name "*.md" ! -path "*/node_modules/*" ! -path "*/.git/*" ! -path "*/.venv/*" ! -path "*/runtime/*" -print0 | sort -z)

# 输出结果
case "$OUTPUT_FORMAT" in
    json)
        echo "{"
        echo "  \"scan_directory\": \"$TARGET_DIR\","
        echo "  \"total_files\": $total_files,"
        echo "  \"files_with_titles\": $files_with_titles,"
        echo "  \"files_without_titles\": $files_without_titles,"
        echo "  \"files\": ["
        for ((i=0; i<total_files; i++)); do
            echo "    {"
            echo "      \"path\": \"${md_paths[$i]}\","
            echo "      \"title\": \"${md_titles[$i]}\","
            echo "      \"has_title\": $([[ "${md_titles[$i]}" != "无标题" ]] && echo "true" || echo "false")"
            if [[ $i -lt $((total_files - 1)) ]]; then
                echo "    },"
            else
                echo "    }"
            fi
        done
        echo "  ]"
        echo "}"
        ;;

    csv)
        echo "路径,标题,有标题"
        for ((i=0; i<total_files; i++)); do
            has_title=$([[ "${md_titles[$i]}" != "无标题" ]] && echo "true" || echo "false")
            echo "\"${md_paths[$i]}\",\"${md_titles[$i]}\",$has_title"
        done
        ;;

    tree)
        echo "📚 扫描目录: $TARGET_DIR"
        if [[ -n "$FILTER" ]]; then
            echo "🔍 过滤条件: $FILTER"
        fi
        echo "===================="
        echo ""

        for ((i=0; i<total_files; i++)); do
            echo "📄 ${md_paths[$i]}"
            echo "   └─ ${md_titles[$i]}"
            echo ""
        done

        if [[ "$SHOW_STATS" == true ]]; then
            echo "===================="
            echo "📊 统计信息："
            echo "   总文件数: $total_files"
            echo "   有标题: $files_with_titles"
            echo "   无标题: $files_without_titles"
            echo "✅ 扫描完成"
        fi
        ;;
esac