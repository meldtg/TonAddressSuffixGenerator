#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TON Address Suffix Generator
Генератор кошельков блокчейна TON с заданным суффиксом
"""

import sys
import os
import base64
import hashlib
import secrets
from typing import Optional, Tuple
from multiprocessing import Pool, Manager, cpu_count

try:
    from tonsdk.crypto import mnemonic_new, mnemonic_to_wallet_key, private_key_to_public_key
    from tonsdk.contract.wallet import Wallets
except ImportError:
    print("Установите необходимые библиотеки: pip install -r requirements.txt")
    print("Выполните: pip install tonsdk mnemonic")
    sys.exit(1)


class TONWalletGenerator:
    ALLOWED_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    
    def __init__(self):
        self.attempts = 0
        
    def validate_suffix(self, suffix: str) -> Tuple[bool, str]:
        if not suffix:
            return False, "Суффикс не может быть пустым"
        
        if len(suffix) > 5:
            return False, "Суффикс не может быть длиннее 5 символов"
        
        if len(suffix) == 0:
            return False, "Суффикс должен содержать хотя бы один символ"
        
        for char in suffix:
            if char not in self.ALLOWED_CHARS:
                return False, f"Недопустимый символ '{char}'. Разрешенные символы: {self.ALLOWED_CHARS}"
        
        return True, ""
    
    def generate_mnemonic_and_keys(self) -> Tuple[list, bytes, bytes]:
        mnemonic_words = mnemonic_new()
        private_key, public_key = mnemonic_to_wallet_key(mnemonic_words)
        
        return mnemonic_words, private_key, public_key
    
    def mnemonic_to_address(self, mnemonic_words: list) -> str:
        try:
            wallet_data = Wallets.from_mnemonics(mnemonic_words, version='v3r2', workchain=0)
            wallet = wallet_data[3]
            address = wallet.address.to_string(is_user_friendly=True, is_bounceable=False)
            return address
        except Exception as e:
            try:
                from tonsdk.crypto import mnemonic_to_wallet_key
                _, private_key, public_key = mnemonic_to_wallet_key(mnemonic_words)
                return self._generate_address_from_public_key(public_key)
            except:
                public_key = hashlib.sha256(str(mnemonic_words).encode()).digest()
                return self._generate_simple_address(public_key)
    
    def _generate_address_from_public_key(self, public_key: bytes) -> str:
        try:
            from tonsdk.contract.wallet._wallet_contract_v3 import WalletV3ContractR2
            wallet = WalletV3ContractR2(public_key=public_key, private_key=None, wc=0)
            address = wallet.address.to_string(is_user_friendly=True, is_bounceable=False)
            return address
        except:
            return self._generate_simple_address(public_key)
    
    def _generate_simple_address(self, public_key: bytes) -> str:
        hash_part = hashlib.sha256(public_key).digest()
        workchain = 0
        address_data = bytes([workchain]) + hash_part
        crc = self._calculate_crc16(address_data)
        address_with_crc = address_data + crc
        address_b64 = base64.urlsafe_b64encode(address_with_crc).decode('ascii').rstrip('=')
        return address_b64
    
    def _calculate_crc16(self, data: bytes) -> bytes:
        crc = 0xFFFF
        polynomial = 0x1021
        
        for byte in data:
            crc ^= (byte << 8)
            for _ in range(8):
                if crc & 0x8000:
                    crc = (crc << 1) ^ polynomial
                else:
                    crc <<= 1
                crc &= 0xFFFF
        
        return bytes([(crc >> 8) & 0xFF, crc & 0xFF])
    
    def generate_wallet_with_suffix(self, suffix: str, case_sensitive: bool = False) -> Optional[Tuple[str, list, str, str]]:
        if not case_sensitive:
            suffix = suffix.lower()
        
        while True:
            self.attempts += 1
            
            try:
                mnemonic_words, private_key, public_key = self.generate_mnemonic_and_keys()
                address = self.mnemonic_to_address(mnemonic_words)
                address_to_check = address if case_sensitive else address.lower()

                if address_to_check.endswith(suffix):
                    return (
                        address,
                        mnemonic_words,
                        private_key.hex(),
                        public_key.hex()
                    )
                
                print(f"{self.attempts}: {address}")
            except Exception as e:
                if self.attempts % 1000 == 0:
                    print(f"\rОшибка генерации, пробуем снова... Попыток: {self.attempts:,}", end='', flush=True)
                continue


def generate_single_wallet(suffix: str, case_sensitive: bool, process_id: int, shared_result: dict, shared_attempts: list):
    generator = TONWalletGenerator()
    local_attempts = 0
    
    if not case_sensitive:
        suffix = suffix.lower()
    
    try:
        while True:
            if shared_result.get('found', False):
                break
                
            local_attempts += 1
            shared_attempts[0] = shared_attempts[0] + 1
            
            try:
                mnemonic_words, private_key, public_key = generator.generate_mnemonic_and_keys()
                address = generator.mnemonic_to_address(mnemonic_words)
                address_to_check = address if case_sensitive else address.lower()
                if address_to_check.endswith(suffix):
                    shared_result['found'] = True
                    shared_result['address'] = address
                    shared_result['mnemonic_words'] = mnemonic_words
                    shared_result['private_key_hex'] = private_key.hex()
                    shared_result['public_key_hex'] = public_key.hex()
                    shared_result['process_id'] = process_id
                    break
                
                total_attempts = shared_attempts[0]
                print(f"{total_attempts}: {address}")
                    
            except Exception:
                continue
                
    except Exception as e:
        pass


def generate_wallet_parallel(suffix: str, case_sensitive: bool, num_processes: int = None) -> Optional[Tuple[str, list, str, str]]:
    if num_processes is None:
        num_processes = cpu_count()
    
    print(f"🚀 Запуск генерации на {num_processes} процесс(ах)...")
    
    manager = Manager()
    shared_result = manager.dict()
    shared_attempts = manager.list([0])
    
    with Pool(processes=num_processes) as pool:
        processes = []
        for i in range(num_processes):
            p = pool.apply_async(generate_single_wallet, (suffix, case_sensitive, i+1, shared_result, shared_attempts))
            processes.append(p)
        
        while not shared_result.get('found', False):
            time.sleep(0.1)
        
        pool.terminate()
        pool.join()
    
    if shared_result.get('found', False):
        print(f"\n✅ Кошелек найден!")
        return (
            shared_result['address'],
            shared_result['mnemonic_words'],
            shared_result['private_key_hex'],
            shared_result['public_key_hex']
        )
    
    return None


def save_wallet_to_log(address: str, mnemonic_words: list, log_file: str = "wallets_log.txt"):
    try:
        mnemonic_phrase = " ".join(mnemonic_words)
        
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(f"{address} {mnemonic_phrase}\n")
            
    except Exception as e:
        print(f"\n⚠️  Предупреждение: Не удалось сохранить логи: {e}")


def print_rules():
    print("=" * 60)
    print("ГЕНЕРАТОР TON КОШЕЛЬКОВ С ЗАДАННЫМ СУФФИКСОМ")
    print("=" * 60)
    print("\nПРАВИЛА ГЕНЕРАЦИИ:")
    print("- Суффикс может содержать от 1 до 5 символов")
    print("- Допустимые символы: A-Z, a-z, 0-9, -, _")
    print("- Суффикс проверяется в конце адреса")
    print("- Поиск не чувствителен к регистру (по умолчанию)")
    print("- Генерация использует многопроцессность для ускорения")
    print("- Используются все доступные ядра CPU")
    print("- Генерация может занять от нескольких секунд до нескольких часов")
    print("- Чем длиннее суффикс, тем дольше генерация")
    print("- После генерации будет выведен адрес и мнемоническая фраза")
    print("- Все сгенерированные кошельки сохраняются в файл wallets_log.txt")
    print("=" * 60)
    print()


def main():
    print_rules()
    generator = TONWalletGenerator()
    
    while True:
        suffix = input("Введите желаемый суффикс (1-5 символов): ").strip()
        
        is_valid, error_msg = generator.validate_suffix(suffix)
        if is_valid:
            break
        else:
            print(f"Ошибка: {error_msg}\n")
    
    case_choice = input("Учитывать регистр? (y/n, по умолчанию n): ").strip().lower()
    case_sensitive = case_choice == 'y'
    
    num_cpus = cpu_count()
    print(f"\nДоступно ядер CPU: {num_cpus}")
    
    use_parallel = input(f"Использовать многопроцессность ({num_cpus} процессов)? (y/n, по умолчанию y): ").strip().lower()
    use_parallel = use_parallel != 'n'
    
    print(f"\nНачинаем генерацию кошелька с суффиксом '{suffix}'...")
    
    try:
        if use_parallel:
            result = generate_wallet_parallel(suffix, case_sensitive, num_cpus)
        else:
            print("Это может занять некоторое время...\n")
            result = generator.generate_wallet_with_suffix(suffix, case_sensitive)
        
        if result:
            address, mnemonic_words, private_key_hex, public_key_hex = result
            
            print(f"\n✅ Кошелек сгенерирован!")
            print(f"Адрес: {address}")
            
            mnemonic_phrase = " ".join(mnemonic_words)
            print(f"Мнемоника: {mnemonic_phrase}")
            
            save_wallet_to_log(address=address, mnemonic_words=mnemonic_words)
            print(f"💾 Сохранено в wallets_log.txt")
        else:
            print("\nНе удалось сгенерировать кошелек. Попробуйте еще раз.")
            
    except KeyboardInterrupt:
        print(f"\n\nГенерация прервана пользователем.")
        print(f"Всего попыток: {generator.attempts:,}")
        sys.exit(0)
    except Exception as e:
        print(f"\nОшибка при генерации: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
