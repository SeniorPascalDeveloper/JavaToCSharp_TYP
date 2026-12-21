package com.company;
import java.lang.Math;

public class Main {
    final int LIMIT = 100;

    public      static void main(String[] args) {
        int sum = 0;
        for (int i = 1; i <= 10; i++) {
            sum  += i;
            if (sum >= LIMIT && i != 0) {
                break;
            }
        }
        System.out.println(sum);
    }
}
