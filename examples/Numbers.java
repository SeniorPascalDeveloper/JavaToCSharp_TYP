package study;

public class Numbers {
    public static int square(int x) {
        return x * x;
    }

    public static void main(String[] args) {
        int n = 3;
        do {
            System.out.println("Квадрат = " + square(n));
            n--;
        } while (n > 0);
        boolean ok = square(4) == 16;
        if (ok) {
            System.out.println(ok);
        } else {
            System.out.println("Ошибка");
        }
    }
}
