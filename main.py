#!/usr/bin/env python3
"""
Offline Map Annotator - Desktop application for drawing on offline maps
Features: Download maps, draw annotations, add notes to markers, save projects
"""

import sys
import json
import os
from datetime import datetime
from pathlib import Path
import urllib.request
import urllib.error

from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QLabel, QFileDialog, 
                             QMessageBox, QInputDialog, QComboBox, QSpinBox,
                             QColorDialog, QScrollArea)
from PyQt5.QtGui import QPainter, QPixmap, QImage, QColor, QPen, QBrush, QFont
from PyQt5.QtCore import Qt, QPoint, QRect, pyqtSignal, QObject

# Constants
MAPS_DIR = Path("maps")
PROJECTS_DIR = Path("projects")
TILE_SIZE = 256
DEFAULT_ZOOM = 13

# Ensure directories exist
MAPS_DIR.mkdir(exist_ok=True)
PROJECTS_DIR.mkdir(exist_ok=True)


class Marker:
    """Represents a marker/point on the map"""
    def __init__(self, x, y, note="", marker_id=None):
        self.x = x
        self.y = y
        self.note = note
        self.marker_id = marker_id or datetime.now().isoformat()
        self.color = QColor(255, 0, 0)  # Red by default
    
    def to_dict(self):
        return {
            "x": self.x,
            "y": self.y,
            "note": self.note,
            "marker_id": self.marker_id,
            "color": self.color.getRgb()
        }
    
    @staticmethod
    def from_dict(data):
        marker = Marker(data["x"], data["y"], data["note"], data["marker_id"])
        marker.color = QColor(*data["color"])
        return marker


class DrawingCanvas(QWidget):
    """Canvas for drawing and displaying map with annotations"""
    
    markerAdded = pyqtSignal(Marker)
    
    def __init__(self):
        super().__init__()
        self.map_pixmap = None
        self.markers = []
        self.drawing = False
        self.draw_color = QColor(0, 0, 255)  # Blue
        self.draw_width = 2
        self.temp_pixmap = None
        self.pan_start = None
        self.offset_x = 0
        self.offset_y = 0
        self.zoom_level = DEFAULT_ZOOM
        self.selected_marker = None
        
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
    
    def set_map(self, pixmap):
        """Set the map pixmap to display"""
        self.map_pixmap = pixmap
        self.update()
    
    def add_marker(self, x, y, note=""):
        """Add a marker at coordinates"""
        marker = Marker(x - self.offset_x, y - self.offset_y, note)
        marker.color = self.draw_color
        self.markers.append(marker)
        self.markerAdded.emit(marker)
        self.update()
    
    def add_note_to_marker(self, marker_index, note):
        """Add or update note for a marker"""
        if 0 <= marker_index < len(self.markers):
            self.markers[marker_index].note = note
            self.update()
    
    def clear_markers(self):
        """Remove all markers"""
        self.markers = []
        self.update()
    
    def mousePressEvent(self, event):
        """Handle mouse press for drawing/marking"""
        if event.button() == Qt.LeftButton:
            # Check if clicking on existing marker
            for i, marker in enumerate(self.markers):
                marker_x = marker.x + self.offset_x
                marker_y = marker.y + self.offset_y
                if abs(event.x() - marker_x) < 10 and abs(event.y() - marker_y) < 10:
                    self.selected_marker = i
                    return
            
            # Start drawing
            self.drawing = True
            self.temp_pixmap = self.map_pixmap.copy() if self.map_pixmap else None
        
        elif event.button() == Qt.RightButton:
            # Pan/move map
            self.pan_start = QPoint(event.x(), event.y())
        
        elif event.button() == Qt.MiddleButton:
            # Add marker with note
            note, ok = QInputDialog.getText(self, "Add Note", "Enter marker note:")
            if ok:
                self.add_marker(event.x(), event.y(), note)
    
    def mouseMoveEvent(self, event):
        """Handle mouse movement for drawing"""
        if self.drawing and self.temp_pixmap:
            # Draw line
            painter = QPainter(self.temp_pixmap)
            painter.setPen(QPen(self.draw_color, self.draw_width))
            painter.drawPoint(event.x(), event.y())
            self.update()
        
        elif self.pan_start:
            # Pan map
            delta_x = event.x() - self.pan_start.x()
            delta_y = event.y() - self.pan_start.y()
            self.offset_x += delta_x
            self.offset_y += delta_y
            self.pan_start = QPoint(event.x(), event.y())
            self.update()
    
    def mouseReleaseEvent(self, event):
        """Handle mouse release"""
        if event.button() == Qt.LeftButton:
            if self.drawing and self.temp_pixmap:
                self.map_pixmap = self.temp_pixmap
                self.temp_pixmap = None
            self.drawing = False
            self.update()
        
        elif event.button() == Qt.RightButton:
            self.pan_start = None
    
    def mouseDoubleClickEvent(self, event):
        """Double click to add note to marker"""
        if self.selected_marker is not None:
            note, ok = QInputDialog.getText(self, "Edit Note", "Enter marker note:",
                                           text=self.markers[self.selected_marker].note)
            if ok:
                self.add_note_to_marker(self.selected_marker, note)
                self.selected_marker = None
    
    def paintEvent(self, event):
        """Paint the map and markers"""
        painter = QPainter(self)
        
        # Draw map
        if self.map_pixmap:
            painter.drawPixmap(self.offset_x, self.offset_y, self.map_pixmap)
        else:
            painter.fillRect(self.rect(), QColor(240, 240, 240))
            painter.drawText(50, 50, "No map loaded. Download a map first.")
        
        # Draw markers
        for i, marker in enumerate(self.markers):
            x = marker.x + self.offset_x
            y = marker.y + self.offset_y
            
            # Draw circle
            painter.setPen(QPen(marker.color, 2))
            painter.setBrush(QBrush(marker.color))
            painter.drawEllipse(x - 8, y - 8, 16, 16)
            
            # Draw note if exists
            if marker.note:
                painter.setPen(QPen(Qt.black, 1))
                painter.setFont(QFont("Arial", 8))
                painter.drawText(x + 12, y, marker.note[:20])
        
        # Draw temp drawing
        if self.temp_pixmap and self.drawing:
            painter.drawPixmap(self.offset_x, self.offset_y, self.temp_pixmap)
    
    def get_project_data(self):
        """Get current drawing data for saving"""
        return {
            "markers": [m.to_dict() for m in self.markers],
            "offset_x": self.offset_x,
            "offset_y": self.offset_y,
            "zoom_level": self.zoom_level
        }
    
    def load_project_data(self, data):
        """Load drawing data from saved project"""
        self.markers = [Marker.from_dict(m) for m in data.get("markers", [])]
        self.offset_x = data.get("offset_x", 0)
        self.offset_y = data.get("offset_y", 0)
        self.zoom_level = data.get("zoom_level", DEFAULT_ZOOM)
        self.update()


class OfflineMapAnnotator(QMainWindow):
    """Main application window"""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Offline Map Annotator")
        self.setGeometry(100, 100, 1200, 800)
        
        self.current_map_file = None
        self.current_project_file = None
        
        # Setup UI
        self.setup_ui()
        self.show()
    
    def setup_ui(self):
        """Setup the user interface"""
        main_widget = QWidget()
        main_layout = QHBoxLayout()
        
        # Left panel - Controls
        left_panel = QVBoxLayout()
        
        # Map download section
        left_panel.addWidget(QLabel("📍 Map Download"))
        
        self.latitude_input = QSpinBox()
        self.latitude_input.setRange(-90, 90)
        self.latitude_input.setValue(35)  # Tehran latitude
        left_panel.addWidget(QLabel("Latitude:"))
        left_panel.addWidget(self.latitude_input)
        
        self.longitude_input = QSpinBox()
        self.longitude_input.setRange(-180, 180)
        self.longitude_input.setValue(51)  # Tehran longitude
        left_panel.addWidget(QLabel("Longitude:"))
        left_panel.addWidget(self.longitude_input)
        
        self.zoom_input = QSpinBox()
        self.zoom_input.setRange(1, 18)
        self.zoom_input.setValue(DEFAULT_ZOOM)
        left_panel.addWidget(QLabel("Zoom Level:"))
        left_panel.addWidget(self.zoom_input)
        
        download_btn = QPushButton("⬇️ Download Map")
        download_btn.clicked.connect(self.download_map)
        left_panel.addWidget(download_btn)
        
        # Drawing section
        left_panel.addWidget(QLabel("\n🎨 Drawing Tools"))
        
        color_btn = QPushButton("🎨 Draw Color")
        color_btn.clicked.connect(self.choose_draw_color)
        left_panel.addWidget(color_btn)
        
        self.width_spinbox = QSpinBox()
        self.width_spinbox.setRange(1, 20)
        self.width_spinbox.setValue(2)
        left_panel.addWidget(QLabel("Draw Width:"))
        left_panel.addWidget(self.width_spinbox)
        
        clear_btn = QPushButton("🗑️ Clear Drawing")
        clear_btn.clicked.connect(self.clear_drawing)
        left_panel.addWidget(clear_btn)
        
        # Project section
        left_panel.addWidget(QLabel("\n💾 Project"))
        
        save_btn = QPushButton("💾 Save Project")
        save_btn.clicked.connect(self.save_project)
        left_panel.addWidget(save_btn)
        
        load_btn = QPushButton("📂 Load Project")
        load_btn.clicked.connect(self.load_project)
        left_panel.addWidget(load_btn)
        
        new_btn = QPushButton("📄 New Project")
        new_btn.clicked.connect(self.new_project)
        left_panel.addWidget(new_btn)
        
        # Info section
        left_panel.addWidget(QLabel("\n📋 Instructions"))
        info_label = QLabel(
            "Left Click: Draw\n"
            "Right Click: Pan\n"
            "Middle Click: Add Marker\n"
            "Double Click: Edit Note"
        )
        info_label.setStyleSheet("background-color: #f0f0f0; padding: 10px; border-radius: 5px;")
        left_panel.addWidget(info_label)
        
        left_panel.addStretch()
        
        left_panel_widget = QWidget()
        left_panel_widget.setLayout(left_panel)
        left_panel_widget.setMaximumWidth(250)
        left_panel_widget.setStyleSheet("background-color: #f9f9f9; border-right: 1px solid #ddd;")
        
        # Canvas - Main drawing area
        self.canvas = DrawingCanvas()
        
        # Main layout
        main_layout.addWidget(left_panel_widget, 0)
        main_layout.addWidget(self.canvas, 1)
        
        main_widget.setLayout(main_layout)
        self.setCentralWidget(main_widget)
    
    def download_map(self):
        """Download map tiles from OpenStreetMap"""
        lat = self.latitude_input.value()
        lon = self.longitude_input.value()
        zoom = self.zoom_input.value()
        
        try:
            QMessageBox.information(self, "Downloading", 
                                   f"Downloading map for Lat: {lat}, Lon: {lon}, Zoom: {zoom}...\n"
                                   "This may take a moment.")
            
            # Convert lat/lon to tile coordinates
            tile_x, tile_y = self.lat_lon_to_tile(lat, lon, zoom)
            
            # Create map image (3x3 tiles)
            map_image = QImage(TILE_SIZE * 3, TILE_SIZE * 3, QImage.Format_RGB32)
            map_image.fill(QColor(255, 255, 255))
            painter = QPainter(map_image)
            
            # Download 3x3 tiles
            for dx in range(-1, 2):
                for dy in range(-1, 2):
                    x = tile_x + dx
                    y = tile_y + dy
                    
                    tile_path = MAPS_DIR / f"tile_{zoom}_{x}_{y}.png"
                    
                    if not tile_path.exists():
                        # Download from OpenStreetMap
                        url = f"https://tile.openstreetmap.org/{zoom}/{x}/{y}.png"
                        try:
                            urllib.request.urlretrieve(url, tile_path)
                        except Exception as e:
                            print(f"Failed to download tile {x},{y}: {e}")
                            continue
                    
                    if tile_path.exists():
                        tile_pixmap = QPixmap(str(tile_path))
                        painter.drawPixmap(
                            (dx + 1) * TILE_SIZE,
                            (dy + 1) * TILE_SIZE,
                            tile_pixmap
                        )
            
            painter.end()
            
            # Save combined map
            self.current_map_file = MAPS_DIR / f"map_{lat}_{lon}_{zoom}.png"
            map_image.save(str(self.current_map_file))
            
            # Load into canvas
            pixmap = QPixmap(str(self.current_map_file))
            self.canvas.set_map(pixmap)
            self.canvas.zoom_level = zoom
            
            QMessageBox.information(self, "Success", f"Map downloaded and saved!")
        
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to download map: {str(e)}")
    
    @staticmethod
    def lat_lon_to_tile(lat, lon, zoom):
        """Convert latitude/longitude to tile coordinates"""
        import math
        n = 2.0 ** zoom
        x = int((lon + 180.0) / 360.0 * n)
        y = int((1.0 - math.log(math.tan(math.radians(lat)) + 1.0 / math.cos(math.radians(lat))) / math.pi) / 2.0 * n)
        return x, y
    
    def choose_draw_color(self):
        """Open color picker"""
        color = QColorDialog.getColor(self.canvas.draw_color, self, "Choose Draw Color")
        if color.isValid():
            self.canvas.draw_color = color
    
    def clear_drawing(self):
        """Clear all drawings and markers"""
        reply = QMessageBox.question(self, "Clear", 
                                     "Clear all drawings and markers?",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.canvas.clear_markers()
    
    def save_project(self):
        """Save current project"""
        if not self.current_map_file:
            QMessageBox.warning(self, "Warning", "Load a map first!")
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save Project", str(PROJECTS_DIR), "JSON Files (*.json)"
        )
        
        if file_path:
            project_data = {
                "map_file": str(self.current_map_file),
                "timestamp": datetime.now().isoformat(),
                "drawing": self.canvas.get_project_data()
            }
            
            with open(file_path, 'w') as f:
                json.dump(project_data, f, indent=2)
            
            self.current_project_file = file_path
            QMessageBox.information(self, "Success", "Project saved!")
    
    def load_project(self):
        """Load a saved project"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Load Project", str(PROJECTS_DIR), "JSON Files (*.json)"
        )
        
        if file_path:
            try:
                with open(file_path, 'r') as f:
                    project_data = json.load(f)
                
                # Load map
                map_file = project_data.get("map_file")
                if map_file and os.path.exists(map_file):
                    pixmap = QPixmap(map_file)
                    self.canvas.set_map(pixmap)
                    self.current_map_file = map_file
                
                # Load drawing
                self.canvas.load_project_data(project_data.get("drawing", {}))
                self.current_project_file = file_path
                
                QMessageBox.information(self, "Success", "Project loaded!")
            
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to load project: {str(e)}")
    
    def new_project(self):
        """Start a new project"""
        reply = QMessageBox.question(self, "New Project",
                                     "Start a new project? Unsaved work will be lost.",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.canvas.clear_markers()
            self.canvas.map_pixmap = None
            self.canvas.offset_x = 0
            self.canvas.offset_y = 0
            self.current_project_file = None
            self.canvas.update()


def main():
    app = QApplication(sys.argv)
    window = OfflineMapAnnotator()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
