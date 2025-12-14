from typing import Dict, Any, Optional
import re
from datetime import datetime, timedelta
from sensors.sensor_manager import SensorManager

class CommandHandler:
    def __init__(self, sensor_manager: SensorManager):
        self.sensor_manager = sensor_manager
        self.command_patterns = {
            'light_control': r'(ışığı?|lambayı?)\s*(aç|kapat|yak|söndür)',
            'temperature_query': r'(sıcaklık|ısı)\s*(kaç|ne)',
            'motion_query': r'(hareket|hareket var mı)',
            'energy_query': r'(enerji|elektrik)\s*(tüketimi|kullanımı)',
            'history_query': r'(son|geçmiş)\s*(\d+)\s*(saat|dakika)'
        }
    
    def process_command(self, text: str) -> Dict[str, Any]:
        """Gelen komutu işle"""
        text = text.lower()
        
        # Komut tipini belirle
        command_type = self._identify_command(text)
        
        if command_type == 'light_control':
            return self._handle_light_control(text)
        elif command_type == 'temperature_query':
            return self._handle_temperature_query(text)
        elif command_type == 'motion_query':
            return self._handle_motion_query(text)
        elif command_type == 'history_query':
            return self._handle_history_query(text)
        else:
            return {'error': 'Komut anlaşılamadı', 'command': text}
    
    def _identify_command(self, text: str) -> Optional[str]:
        """Komut tipini tanımla"""
        for command_type, pattern in self.command_patterns.items():
            if re.search(pattern, text):
                return command_type
        return None
    
    def _handle_light_control(self, text: str) -> Dict[str, Any]:
        """Işık kontrol komutunu işle"""
        # Önce sensör durumunu kontrol et
        light_status = self.sensor_manager.get_current_status('light')
        
        # Işığın açılması/kapatılması
        if re.search(r'aç|yak', text):
            action = 'on'
            # Sensör verisine göre otomatik parlaklık ayarla
            if 'light_sensor' in light_status:
                ambient_light = light_status['light_sensor']['value']
                brightness = self._calculate_brightness(ambient_light)
            else:
                brightness = 100
        else:
            action = 'off'
            brightness = 0
        
        return {
            'action': 'light_control',
            'state': action,
            'brightness': brightness,
            'message': f'Işıklar %{brightness} parlaklıkta {action} konumuna ayarlandı'
        }
    
    def _handle_temperature_query(self, text: str) -> Dict[str, Any]:
        """Sıcaklık sorgusunu işle"""
        temperatures = self.sensor_manager.get_current_status('temperature')
        
        if not temperatures:
            return {'error': 'Sıcaklık sensörü bulunamadı'}
        
        response = "Mevcut sıcaklıklar:\n"
        for sensor_id, data in temperatures.items():
            response += f"{sensor_id}: {data['value']}°{data['unit']}\n"
        
        return {
            'action': 'temperature_query',
            'data': temperatures,
            'message': response.strip()
        }
    
    def _handle_motion_query(self, text: str) -> Dict[str, Any]:
        """Hareket sorgusunu işle"""
        motions = self.sensor_manager.get_current_status('motion')
        
        if not motions:
            return {'error': 'Hareket sensörü bulunamadı'}
        
        active_motions = []
        for sensor_id, data in motions.items():
            if data['value'] > 0:  # Hareket varsa
                active_motions.append(sensor_id)
        
        if active_motions:
            message = f"Hareket var: {', '.join(active_motions)}"
        else:
            message = "Şu anda hareket yok"
        
        return {
            'action': 'motion_query',
            'active_sensors': active_motions,
            'message': message
        }
    
    def _handle_history_query(self, text: str) -> Dict[str, Any]:
        """Geçmiş veri sorgusunu işle"""
        # "son 3 saat" gibi ifadeleri parse et
        match = re.search(r'son\s*(\d+)\s*(saat|dakika)', text)
        if match:
            value = int(match.group(1))
            unit = match.group(2)
            
            if unit == 'saat':
                hours = value
            else:
                hours = value / 60
            
            # Tüm sensörlerin son X saatlik verisini getir
            all_sensors = self.sensor_manager.get_current_status()
            history = {}
            
            for sensor_id in all_sensors.keys():
                history[sensor_id] = self.sensor_manager.get_sensor_history(
                    sensor_id, hours
                )
            
            return {
                'action': 'history_query',
                'hours': hours,
                'data': history,
                'message': f'Son {hours} saatlik veriler getirildi'
            }
        
        return {'error': 'Süre belirtilmedi'}
    
    def _calculate_brightness(self, ambient_light: float) -> int:
        """Ortam ışığına göre parlaklık hesapla"""
        if ambient_light < 10:
            return 100
        elif ambient_light < 50:
            return 75
        elif ambient_light < 100:
            return 50
        else:
            return 25