#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
import json
import markdown
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QListWidget, QListWidgetItem, QTextEdit, QPushButton, QLineEdit,
    QSplitter, QMessageBox, QInputDialog, QMenu, QAction, QLabel
)
from PyQt5.QtCore import Qt, QSize, pyqtSignal
from PyQt5.QtGui import QFont, QColor, QPalette, QSyntaxHighlighter, QTextCharFormat, QTextCursor


class MarkdownHighlighter(QSyntaxHighlighter):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.highlight_rules = []
        
        heading_format = QTextCharFormat()
        heading_format.setForeground(QColor("#4183C4"))
        heading_format.setFontWeight(75)
        self.highlight_rules.append((r'^#{1,6}\s.*$', heading_format))
        
        bold_format = QTextCharFormat()
        bold_format.setFontWeight(75)
        self.highlight_rules.append((r'\*\*.*?\*\*', bold_format))
        self.highlight_rules.append((r'__.*?__', bold_format))
        
        italic_format = QTextCharFormat()
        italic_format.setFontItalic(True)
        self.highlight_rules.append((r'\*.*?\*', italic_format))
        self.highlight_rules.append((r'_.*?_', italic_format))
        
        link_format = QTextCharFormat()
        link_format.setForeground(QColor("#4183C4"))
        link_format.setFontUnderline(True)
        self.highlight_rules.append((r'\[.*?\]\(.*?\)', link_format))
        
        code_format = QTextCharFormat()
        code_format.setForeground(QColor("#008080"))
        code_format.setFontFamily("Consolas")
        self.highlight_rules.append((r'`[^`]*`', code_format))
        
        code_block_format = QTextCharFormat()
        code_block_format.setForeground(QColor("#008080"))
        code_block_format.setFontFamily("Consolas")
        
        import re
        self.code_block_start = re.compile(r'^```\w*$')
        self.code_block_end = re.compile(r'^```$')
        
        self.highlight_rules.append((r'^\s*[-*+]\s', heading_format))
        
        import re
        self.highlight_patterns = [(re.compile(pattern), fmt) for pattern, fmt in self.highlight_rules]

    def highlightBlock(self, text):
        for pattern, fmt in self.highlight_patterns:
            for match in pattern.finditer(text):
                start, end = match.span()
                self.setFormat(start, end - start, fmt)
        
        self.setCurrentBlockState(0)
        
        if self.previousBlockState() == 1:
            if self.code_block_end.match(text):
                self.setCurrentBlockState(0)
            else:
                self.setCurrentBlockState(1)
                self.setFormat(0, len(text), self.highlight_rules[5][1])
        else:
            if self.code_block_start.match(text):
                self.setCurrentBlockState(1)


class NoteListWidget(QListWidget):
    note_renamed = pyqtSignal(str, str)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_context_menu)
        self.itemDoubleClicked.connect(self.edit_item)
        self.editing_item = None
    
    def show_context_menu(self, position):
        item = self.itemAt(position)
        menu = QMenu(self)
        
        if item:
            rename_action = QAction("重命名", self)
            rename_action.triggered.connect(lambda: self.edit_item(item))
            menu.addAction(rename_action)
            
            delete_action = QAction("删除", self)
            delete_action.triggered.connect(lambda: self.parent().delete_note(item))
            menu.addAction(delete_action)
        else:
            new_action = QAction("新建笔记", self)
            new_action.triggered.connect(self.parent().new_note)
            menu.addAction(new_action)
        
        menu.exec(self.mapToGlobal(position))
    
    def edit_item(self, item):
        if self.editing_item:
            return
        self.editing_item = item
        old_title = item.text()
        new_title, ok = QInputDialog.getText(
            self, "重命名笔记", "请输入新的笔记名称:", 
            QLineEdit.Normal, old_title
        )
        if ok and new_title.strip() and new_title.strip() != old_title:
            self.note_renamed.emit(old_title, new_title.strip())
        self.editing_item = None


class MarkdownNotesApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Markdown 笔记管理")
        self.setMinimumSize(1200, 700)
        self.resize(1400, 800)
        
        self.notes = {}
        self.current_note = None
        self.notes_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notes.json")
        
        self.init_ui()
        self.load_notes()
        
    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        left_pane = QWidget()
        left_layout = QVBoxLayout(left_pane)
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(10)
        
        left_pane.setStyleSheet("""
            QWidget {
                background-color: #f8f9fa;
            }
            QPushButton {
                background-color: #4183C4;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3071a9;
            }
            QLineEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 6px 10px;
                background-color: white;
            }
            QLabel {
                color: #333;
                font-weight: bold;
                font-size: 14px;
            }
        """)
        
        header_label = QLabel("📝 笔记列表")
        header_label.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        left_layout.addWidget(header_label)
        
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 搜索笔记标题或内容...")
        self.search_input.textChanged.connect(self.search_notes)
        left_layout.addWidget(self.search_input)
        
        button_layout = QHBoxLayout()
        
        self.new_button = QPushButton("新建笔记")
        self.new_button.setMinimumHeight(35)
        self.new_button.clicked.connect(self.new_note)
        button_layout.addWidget(self.new_button)
        
        self.delete_button = QPushButton("删除")
        self.delete_button.setMinimumHeight(35)
        self.delete_button.setStyleSheet("""
            QPushButton {
                background-color: #dc3545;
            }
            QPushButton:hover {
                background-color: #c82333;
            }
        """)
        self.delete_button.clicked.connect(self.delete_current_note)
        button_layout.addWidget(self.delete_button)
        
        left_layout.addLayout(button_layout)
        
        self.note_list = NoteListWidget(self)
        self.note_list.setMinimumWidth(200)
        self.note_list.setStyleSheet("""
            QListWidget {
                border: 1px solid #ddd;
                border-radius: 4px;
                background-color: white;
                font-size: 13px;
            }
            QListWidget::item {
                padding: 8px;
                border-bottom: 1px solid #eee;
            }
            QListWidget::item:selected {
                background-color: #e8f4fc;
                color: #333;
            }
            QListWidget::item:hover {
                background-color: #f5f5f5;
            }
        """)
        self.note_list.itemClicked.connect(self.select_note)
        self.note_list.note_renamed.connect(self.rename_note)
        left_layout.addWidget(self.note_list)
        
        middle_right_splitter = QSplitter(Qt.Horizontal)
        
        middle_pane = QWidget()
        middle_layout = QVBoxLayout(middle_pane)
        middle_layout.setContentsMargins(10, 10, 5, 10)
        middle_layout.setSpacing(10)
        
        middle_pane.setStyleSheet("""
            QWidget {
                background-color: #ffffff;
            }
            QLabel {
                color: #333;
                font-weight: bold;
                font-size: 14px;
            }
        """)
        
        editor_label = QLabel("✏️ Markdown 编辑器")
        editor_label.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        middle_layout.addWidget(editor_label)
        
        self.editor = QTextEdit()
        self.editor.setPlaceholderText("在这里输入 Markdown 内容...")
        self.editor.setFont(QFont("Consolas", 12))
        self.editor.setLineWrapMode(QTextEdit.WidgetWidth)
        self.editor.setStyleSheet("""
            QTextEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 10px;
                background-color: #fefefe;
                selection-background-color: #b4d7fe;
            }
        """)
        self.highlighter = MarkdownHighlighter(self.editor.document())
        self.editor.textChanged.connect(self.on_text_changed)
        middle_layout.addWidget(self.editor)
        
        middle_right_splitter.addWidget(middle_pane)
        
        right_pane = QWidget()
        right_layout = QVBoxLayout(right_pane)
        right_layout.setContentsMargins(5, 10, 10, 10)
        right_layout.setSpacing(10)
        
        right_pane.setStyleSheet("""
            QWidget {
                background-color: #ffffff;
            }
            QLabel {
                color: #333;
                font-weight: bold;
                font-size: 14px;
            }
        """)
        
        preview_label = QLabel("👁️ 实时预览")
        preview_label.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        right_layout.addWidget(preview_label)
        
        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFont(QFont("Microsoft YaHei", 11))
        self.preview.setStyleSheet("""
            QTextEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 10px;
                background-color: #fafafa;
            }
        """)
        right_layout.addWidget(self.preview)
        
        middle_right_splitter.addWidget(right_pane)
        middle_right_splitter.setSizes([500, 500])
        middle_right_splitter.setStretchFactor(0, 1)
        middle_right_splitter.setStretchFactor(1, 1)
        
        main_splitter = QSplitter(Qt.Horizontal)
        main_splitter.addWidget(left_pane)
        main_splitter.addWidget(middle_right_splitter)
        main_splitter.setSizes([300, 1000])
        main_splitter.setStretchFactor(0, 0)
        main_splitter.setStretchFactor(1, 1)
        
        main_layout.addWidget(main_splitter)
        
        self.statusBar().showMessage("就绪 | 选中笔记开始编辑")
        
    def load_notes(self):
        if os.path.exists(self.notes_file):
            try:
                with open(self.notes_file, 'r', encoding='utf-8') as f:
                    self.notes = json.load(f)
                self.refresh_note_list()
                self.statusBar().showMessage(f"已加载 {len(self.notes)} 条笔记")
            except Exception as e:
                QMessageBox.warning(self, "加载失败", f"无法加载笔记: {str(e)}")
        else:
            self.notes = {
                "欢迎使用": "# 欢迎使用 Markdown 笔记管理\n\n这是一个轻量级的 Markdown 笔记工具。\n\n## 功能特点\n\n- 左侧是笔记列表，支持新建、删除、重命名\n- 中间是 Markdown 编辑器\n- 右侧是实时预览\n- 数据保存在本地 JSON 文件\n\n## 示例代码\n\n```python\nprint('Hello, World!')\n```\n\n## 示例表格\n\n| 功能 | 描述 | 状态 |\n|------|------|------|\n| 编辑 | Markdown 实时预览 | ✅ |\n| 搜索 | 按标题和内容搜索 | ✅ |\n| 存储 | 本地 JSON 文件 | ✅ |\n"
            }
            self.refresh_note_list()
            self.save_notes()
    
    def save_notes(self):
        try:
            with open(self.notes_file, 'w', encoding='utf-8') as f:
                json.dump(self.notes, f, ensure_ascii=False, indent=2)
            self.statusBar().showMessage("笔记已保存")
        except Exception as e:
            QMessageBox.warning(self, "保存失败", f"无法保存笔记: {str(e)}")
    
    def refresh_note_list(self, filter_text=""):
        current_scroll = self.note_list.verticalScrollBar().value()
        self.note_list.clear()
        
        for title in sorted(self.notes.keys()):
            if filter_text:
                content = self.notes[title]
                if filter_text.lower() not in title.lower() and filter_text.lower() not in content.lower():
                    continue
            item = QListWidgetItem(title)
            item.setData(Qt.UserRole, title)
            self.note_list.addItem(item)
        
        self.note_list.verticalScrollBar().setValue(current_scroll)
        
        if self.current_note and self.current_note in self.notes:
            items = self.note_list.findItems(self.current_note, Qt.MatchExactly)
            if items:
                self.note_list.setCurrentItem(items[0])
    
    def new_note(self):
        title, ok = QInputDialog.getText(
            self, "新建笔记", "请输入笔记名称:", 
            QLineEdit.Normal, ""
        )
        if ok and title.strip():
            title = title.strip()
            if title in self.notes:
                QMessageBox.warning(self, "名称重复", f"笔记 '{title}' 已存在！")
                return
            self.notes[title] = f"# {title}\n\n请在此输入笔记内容..."
            self.refresh_note_list()
            self.save_notes()
            
            items = self.note_list.findItems(title, Qt.MatchExactly)
            if items:
                self.note_list.setCurrentItem(items[0])
                self.select_note(items[0])
    
    def select_note(self, item):
        if self.current_note and self.current_note in self.notes:
            current_content = self.editor.toPlainText()
            if current_content != self.notes[self.current_note]:
                self.notes[self.current_note] = current_content
                self.save_notes()
        
        title = item.text()
        if title in self.notes:
            self.current_note = title
            self.editor.blockSignals(True)
            self.editor.setPlainText(self.notes[title])
            self.editor.blockSignals(False)
            self.update_preview()
            self.setWindowTitle(f"Markdown 笔记管理 - {title}")
            self.statusBar().showMessage(f"正在编辑: {title}")
    
    def delete_current_note(self):
        current_item = self.note_list.currentItem()
        if current_item:
            self.delete_note(current_item)
    
    def delete_note(self, item):
        title = item.text()
        reply = QMessageBox.question(
            self, "确认删除", 
            f"确定要删除笔记 '{title}' 吗？\n此操作不可撤销。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            if title in self.notes:
                del self.notes[title]
            row = self.note_list.row(item)
            self.note_list.takeItem(row)
            self.save_notes()
            
            if self.current_note == title:
                self.current_note = None
                self.editor.clear()
                self.preview.clear()
                self.setWindowTitle("Markdown 笔记管理")
                self.statusBar().showMessage("笔记已删除")
    
    def rename_note(self, old_title, new_title):
        if new_title in self.notes and new_title != old_title:
            QMessageBox.warning(self, "名称重复", f"笔记 '{new_title}' 已存在！")
            return
        
        if old_title in self.notes:
            self.notes[new_title] = self.notes.pop(old_title)
            if self.current_note == old_title:
                self.current_note = new_title
                self.setWindowTitle(f"Markdown 笔记管理 - {new_title}")
            
            self.refresh_note_list()
            self.save_notes()
            self.statusBar().showMessage(f"笔记已重命名为: {new_title}")
    
    def search_notes(self, text):
        self.refresh_note_list(text)
        if text:
            self.statusBar().showMessage(f"搜索: '{text}'")
        else:
            self.statusBar().showMessage("就绪")
    
    def on_text_changed(self):
        if self.current_note:
            content = self.editor.toPlainText()
            self.notes[self.current_note] = content
            self.update_preview()
    
    def update_preview(self):
        markdown_text = self.editor.toPlainText()
        
        html = markdown.markdown(
            markdown_text,
            extensions=[
                'fenced_code',
                'tables',
                'toc',
                'nl2br',
                'sane_lists'
            ]
        )
        
        css = """
        <style>
            body {
                font-family: 'Microsoft YaHei', 'Segoe UI', sans-serif;
                line-height: 1.6;
                color: #333;
                padding: 20px;
                margin: 0;
            }
            h1 {
                font-size: 28px;
                color: #1a1a1a;
                border-bottom: 2px solid #4183C4;
                padding-bottom: 10px;
                margin-top: 0;
            }
            h2 {
                font-size: 24px;
                color: #2a2a2a;
                border-bottom: 1px solid #ddd;
                padding-bottom: 8px;
            }
            h3 {
                font-size: 20px;
                color: #333;
            }
            h4, h5, h6 {
                font-size: 18px;
                color: #444;
            }
            p {
                margin: 15px 0;
            }
            a {
                color: #4183C4;
                text-decoration: none;
            }
            a:hover {
                text-decoration: underline;
            }
            code {
                font-family: 'Consolas', 'Courier New', monospace;
                background-color: #f4f4f4;
                padding: 2px 6px;
                border-radius: 3px;
                font-size: 14px;
                color: #008080;
            }
            pre {
                background-color: #282c34;
                color: #abb2bf;
                padding: 15px;
                border-radius: 5px;
                overflow-x: auto;
                margin: 15px 0;
            }
            pre code {
                background-color: transparent;
                color: #abb2bf;
                padding: 0;
                font-size: 14px;
            }
            blockquote {
                border-left: 4px solid #4183C4;
                padding-left: 15px;
                margin: 15px 0;
                color: #666;
                background-color: #f8f9fa;
                padding: 10px 15px;
                border-radius: 0 4px 4px 0;
            }
            table {
                border-collapse: collapse;
                width: 100%;
                margin: 15px 0;
                font-size: 14px;
            }
            table th, table td {
                border: 1px solid #ddd;
                padding: 12px 15px;
                text-align: left;
            }
            table th {
                background-color: #4183C4;
                color: white;
                font-weight: bold;
            }
            table tr:nth-child(even) {
                background-color: #f8f9fa;
            }
            table tr:hover {
                background-color: #e8f4fc;
            }
            ul, ol {
                margin: 15px 0;
                padding-left: 30px;
            }
            li {
                margin: 8px 0;
            }
            hr {
                border: none;
                border-top: 2px solid #eee;
                margin: 20px 0;
            }
            img {
                max-width: 100%;
                border-radius: 4px;
            }
        </style>
        """
        
        full_html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            {css}
        </head>
        <body>
            {html}
        </body>
        </html>
        """
        
        self.preview.setHtml(full_html)
    
    def closeEvent(self, event):
        if self.current_note and self.current_note in self.notes:
            current_content = self.editor.toPlainText()
            if current_content != self.notes[self.current_note]:
                self.notes[self.current_note] = current_content
                self.save_notes()
        event.accept()


def main():
    app = QApplication(sys.argv)
    
    app.setStyle('Fusion')
    
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(248, 249, 250))
    palette.setColor(QPalette.WindowText, QColor(51, 51, 51))
    palette.setColor(QPalette.Base, QColor(255, 255, 255))
    palette.setColor(QPalette.AlternateBase, QColor(248, 249, 250))
    palette.setColor(QPalette.ToolTipBase, QColor(255, 255, 255))
    palette.setColor(QPalette.ToolTipText, QColor(51, 51, 51))
    palette.setColor(QPalette.Text, QColor(51, 51, 51))
    palette.setColor(QPalette.Button, QColor(248, 249, 250))
    palette.setColor(QPalette.ButtonText, QColor(51, 51, 51))
    palette.setColor(QPalette.BrightText, QColor(255, 255, 255))
    palette.setColor(QPalette.Highlight, QColor(65, 131, 196))
    palette.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    app.setPalette(palette)
    
    window = MarkdownNotesApp()
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
