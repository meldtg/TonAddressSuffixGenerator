#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TON Address Suffix Generator
Генератор кошельков блокчейна TON с заданным суффиксом
"""

import sys
from typing import Optional, Tuple
from multiprocessing import Pool, Manager, cpu_count
import time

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
        wallet_data = Wallets.from_mnemonics(mnemonic_words, version='v3r2', workchain=0)
        return wallet_data[3].address.to_string(is_user_friendly=True, is_bounceable=False)
    
    def generate_wallet_with_suffix(self, suffix: str, case_sensitive: bool = False) -> Optional[Tuple[str, list, str, str]]:
        suffix_lower = suffix.lower() if not case_sensitive else suffix
        suffix_len = len(suffix)
        
        while True:
            self.attempts += 1
            mnemonic_words, private_key, public_key = self.generate_mnemonic_and_keys()
            address = self.mnemonic_to_address(mnemonic_words)
            
            if case_sensitive:
                if address[-suffix_len:] == suffix:
                    return address, mnemonic_words, private_key.hex(), public_key.hex()
            else:
                if address[-suffix_len:].lower() == suffix_lower:
                    return address, mnemonic_words, private_key.hex(), public_key.hex()
            
            print(f"{self.attempts}: {address}")


def generate_single_wallet(suffix: str, case_sensitive: bool, process_id: int, shared_result: dict, shared_attempts: list):
    generator = TONWalletGenerator()
    suffix_lower = suffix.lower() if not case_sensitive else suffix
    suffix_len = len(suffix)
    check_interval = 100
    
    attempt_count = 0
    while True:
        attempt_count += 1
        if attempt_count % check_interval == 0:
            if shared_result.get('found', False):
                break
        
        shared_attempts[0] = shared_attempts[0] + 1
        mnemonic_words, private_key, public_key = generator.generate_mnemonic_and_keys()
        address = generator.mnemonic_to_address(mnemonic_words)
        
        address_suffix = address[-suffix_len:]
        if (case_sensitive and address_suffix == suffix) or (not case_sensitive and address_suffix.lower() == suffix_lower):
            shared_result['found'] = True
            shared_result['address'] = address
            shared_result['mnemonic_words'] = mnemonic_words
            shared_result['private_key_hex'] = private_key.hex()
            shared_result['public_key_hex'] = public_key.hex()
            shared_result['process_id'] = process_id
            break


def generate_wallet_parallel(suffix: str, case_sensitive: bool, num_processes: int = None) -> Optional[Tuple[str, list, str, str]]:
    if num_processes is None:
        num_processes = cpu_count()
    
    print(f"🚀 Запуск генерации на {num_processes} процесс(ах)...")
    start_time = time.time()
    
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
            total_attempts = shared_attempts[0]
            elapsed = time.time() - start_time
            if total_attempts > 0 and elapsed > 0:
                speed = total_attempts / elapsed
                print(f"\rПопыток: {total_attempts:,} | Скорость: {speed:.0f} попыток/сек | Время: {elapsed:.1f}с", end='', flush=True)
        
        pool.terminate()
        pool.join()
    
    elapsed = time.time() - start_time
    total_attempts = shared_attempts[0]
    
    if shared_result.get('found', False):
        print(f"\n\n✅ Кошелек найден!")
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
