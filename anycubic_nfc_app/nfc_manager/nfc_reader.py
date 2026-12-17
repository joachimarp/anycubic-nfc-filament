import threading
import time
from typing import List, Optional

from smartcard.CardConnection import CardConnection
from smartcard.System import readers
from smartcard.reader.Reader import Reader

# Result codes for tag operations
RESULT_OK = "ok"
RESULT_CANCELED = "canceled"
RESULT_READ_FAILED = "read_failed"
RESULT_WRITE_FAILED = "write_failed"
RESULT_VERIFY_FAILED = "verify_failed"


class CardData:
    """
    Card data
    """

    def __init__(self, page_count: int = 0x2d):
        """
        Create card data object
        :param page_count: Number of pages
        """
        self.pages: list[bytes] = page_count * [b"\x00\x00\x00\x00"]

    def dump(self) -> str:
        """
        Dump the data
        :return: The dump as string
        """
        pages: list[str] = []
        for page, page_data in enumerate(self.pages):
            hex_data: list[str] = [f"{x:02x}" for x in page_data]
            pages.append(f"[Page {page:02x}] {':'.join(hex_data)}")
        return "\n".join(pages)


def _safe_disconnect(connection: Optional[CardConnection]) -> None:
    """
    Disconnect from a card without raising errors
    """
    if connection is None:
        return
    try:
        connection.disconnect()
    except Exception:
        pass


class NFCReader:
    """
    A wrapper for NFC reader devices
    """

    # List of supported readers (each one has a list of strings that need to be part of its name)
    supported_readers: list[list[str]] = [
        ["acr122"],
        ["acr1252", "picc"],  # The ACR1252 will be recognized as two readers: PICC and SAM (SAM won`t work)
        ["acr1552", "picc"],  # The ACR1552 will be recognized as two readers: PICC and SAM (SAM won`t work)
    ]
    preferred_reader: Optional[str] = None

    def __init__(self):
        """
        Create an instance
        """
        self._cancel = threading.Event()
        self._lock = threading.Lock()  # Only one tag operation at a time
        self.reader: Optional[Reader] = self._get_reader_safe()
        checker_thread = threading.Thread(target=self.update_connection_state, name="nfc-reader-watch")
        checker_thread.daemon = True
        checker_thread.start()

    # ------------------------------------------------------------------ reader detection

    def update_connection_state(self) -> None:
        """
        Keep the reader reference up to date (handles unplugging and re-plugging)
        """
        while True:
            new_reader: Optional[Reader] = self._get_reader_safe()
            if str(self.reader) != str(new_reader):
                self.reader = new_reader
            time.sleep(1)

    @classmethod
    def _get_reader_safe(cls) -> Optional[Reader]:
        """
        Get the reader, never raise. On Windows the smart card service stops when the last
        reader is unplugged, which makes readers() raise. Without this the watcher thread died
        and the app never noticed a re-plugged reader.
        """
        try:
            return cls._get_reader()
        except Exception:
            return None

    @classmethod
    def _get_reader(cls) -> Optional[Reader]:
        """
        Get a connection to the reader device
        :return: Reader connection
        """
        available_readers: list[Reader] = readers()
        found_reader: Optional[Reader] = None

        # Check preferred reader
        if cls.preferred_reader:
            for reader in available_readers:
                if cls.preferred_reader.lower() in reader.name.lower():
                    found_reader = reader

        # Check supported readers
        if not found_reader:
            for reader in available_readers:
                # There are multiple supported readers
                for parts in cls.supported_readers:
                    # Each supported reader has multiple parts that the name needs to contain
                    if all(part.lower() in reader.name.lower() for part in parts):
                        found_reader = reader
        return found_reader

    # ------------------------------------------------------------------ low level

    @classmethod
    def _read_page(cls, connection: CardConnection, page: int) -> Optional[bytes]:
        """
        Read from page on card
        :param connection: Connection to the card
        :param page: Page number
        :return: The read data (4 bytes)
        """
        read_page_command: list[int] = [0xFF, 0xB0, 0x00, page, 0x04]
        response, sw1, sw2 = connection.transmit(read_page_command)
        if sw1 == 0x90 and sw2 == 0x00 and len(response) >= 4:
            return bytes(response[:4])
        return None

    @classmethod
    def _write_page(cls, connection: CardConnection, page: int, data: bytes) -> bool:
        """
        Write to page on card
        :param connection: Connection to the card
        :param page: Page number
        :param data: Data to write
        :return: Success state
        """
        write_page_command: List[int] = [0xFF, 0xD6, 0x00, page, 0x04] + list(data)
        response, sw1, sw2 = connection.transmit(write_page_command)
        return sw1 == 0x90 and sw2 == 0x00

    @classmethod
    def _read_uid(cls, connection: CardConnection) -> Optional[str]:
        """
        Read the UID of the card currently on the reader
        :return: UID as hex string or None
        """
        try:
            response, sw1, sw2 = connection.transmit([0xFF, 0xCA, 0x00, 0x00, 0x00])
            if sw1 == 0x90 and sw2 == 0x00 and response:
                return "".join(f"{x:02x}" for x in response)
        except Exception:
            pass
        return None

    # ------------------------------------------------------------------ operation handling

    def cancel(self) -> None:
        """
        Cancel the currently running tag operation
        """
        self._cancel.set()

    @property
    def canceled(self) -> bool:
        return self._cancel.is_set()

    def _begin(self) -> None:
        """
        Start an operation. A still running older operation (e.g. after a page reload) is canceled first.
        """
        if not self._lock.acquire(blocking=False):
            self._cancel.set()
            self._lock.acquire()
        self._cancel.clear()

    def _end(self) -> None:
        self._lock.release()

    def _wait_for_card(self, exclude_uid: Optional[str] = None) -> Optional[CardConnection]:
        """
        Wait for a card. Also waits for the reader to be (re-)connected. Returns None when canceled.
        :param exclude_uid: Ignore the card with this UID (used for batch mode: wait for the NEXT tag)
        :return: The connection to the card
        """
        while not self._cancel.is_set():
            reader: Optional[Reader] = self.reader
            if reader is None:
                time.sleep(0.5)
                continue
            connection: Optional[CardConnection] = None
            try:
                connection = reader.createConnection()
                connection.connect()
            except Exception:
                _safe_disconnect(connection)
                time.sleep(0.4)
                continue
            if exclude_uid:
                uid = self._read_uid(connection)
                if uid is None or uid == exclude_uid:
                    _safe_disconnect(connection)
                    time.sleep(0.4)
                    continue
            return connection
        return None

    # ------------------------------------------------------------------ public API

    def read_card(self, page_count: int = 0x2d) -> tuple[str, Optional[CardData]]:
        """
        Read data from card
        :param page_count: Number of pages on the card
        :return: (result code, card data)
        """
        self._begin()
        try:
            connection = self._wait_for_card()
            if connection is None:
                return RESULT_CANCELED, None
            try:
                data: CardData = CardData(page_count)
                for page in range(0, page_count):
                    d = self._read_page(connection, page)
                    if d is None:
                        print(f"[Error] Failed to read page {page}. Reading cancelled.")
                        return RESULT_READ_FAILED, None
                    data.pages[page] = d
                return RESULT_OK, data
            except Exception as e:
                print(f"[Error] Reading failed: {e}")
                return RESULT_READ_FAILED, None
            finally:
                _safe_disconnect(connection)
        finally:
            self._end()

    def write_card(self, card_data: CardData, page_count: int = 0x2d,
                   exclude_uid: Optional[str] = None) -> tuple[str, Optional[str]]:
        """
        Write data to card and verify it by reading it back
        :param card_data: Data to write
        :param page_count: Number of pages on the card
        :param exclude_uid: Skip the tag with this UID (batch mode)
        :return: (result code, uid of the written tag)
        """
        self._begin()
        try:
            connection = self._wait_for_card(exclude_uid=exclude_uid)
            if connection is None:
                return RESULT_CANCELED, None
            try:
                uid = self._read_uid(connection)
                # Don't write to management data pages
                pages = [p for p in range(len(card_data.pages)) if 0x03 < p < page_count - 5]
                for page in pages:
                    if not self._write_page(connection, page, card_data.pages[page]):
                        print(f"[Error] Failed to write page {page}")
                        return RESULT_WRITE_FAILED, uid
                # Verify
                for page in pages:
                    if self._read_page(connection, page) != bytes(card_data.pages[page]):
                        print(f"[Error] Verification failed on page {page}")
                        return RESULT_VERIFY_FAILED, uid
                return RESULT_OK, uid
            except Exception as e:
                print(f"[Error] Writing failed: {e}")
                return RESULT_WRITE_FAILED, None
            finally:
                _safe_disconnect(connection)
        finally:
            self._end()
